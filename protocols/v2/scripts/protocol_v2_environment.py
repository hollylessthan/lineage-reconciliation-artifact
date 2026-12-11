"""E5: resolve and verify immutable container references before protocol freeze.

Requires Docker/buildx only when resolving tags. No containers are started.
The resulting manifest pins registry manifest digests, not local image IDs.
"""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

DIGEST = re.compile(r"sha256:[0-9a-f]{64}$")


def repository(image):
    name = image.split("@", 1)[0]
    if ":" in name.rsplit("/", 1)[-1]:
        name = name.rsplit(":", 1)[0]
    if not name or any(c.isspace() for c in name):
        raise ValueError(f"invalid image: {image}")
    return name


def pin(image, inspect):
    if "@" in image:
        name, digest = image.rsplit("@", 1)
        if not DIGEST.fullmatch(digest):
            raise ValueError(f"invalid digest: {image}")
        return name + "@" + digest
    # buildx reports the top-level registry manifest digest in the inspect header.
    output = inspect(image)
    matches = re.findall(r"(?m)^Digest:\s*(sha256:[0-9a-f]{64})\s*$", output)
    if len(matches) != 1:
        raise ValueError(f"cannot identify unique registry digest: {image}")
    return repository(image) + "@" + matches[0]


def inspect_registry(image):
    return subprocess.run(["docker", "buildx", "imagetools", "inspect", image],
                          capture_output=True, text=True, check=True, timeout=120).stdout


def lock_images(images, inspect=inspect_registry):
    if not images or len(set(images)) != len(images):
        raise ValueError("image list must be nonempty and unique")
    return {image: pin(image, inspect) for image in sorted(images)}


def validate_lock(images, lock):
    if set(images) != set(lock):
        raise ValueError("image coverage differs from lock")
    for image, pinned in lock.items():
        name, sep, digest = pinned.rpartition("@")
        if not sep or name != repository(image) or not DIGEST.fullmatch(digest):
            raise ValueError(f"invalid immutable reference for {image}")


def digest_of(reference):
    name, sep, digest = reference.rpartition("@")
    return digest if sep and DIGEST.fullmatch(digest) else None


def short_repository(name):
    """Normalize docker.io/library/x and docker.io/x to the short form Docker prints."""
    for prefix in ("docker.io/library/", "docker.io/", "index.docker.io/library/", "index.docker.io/"):
        if name.startswith(prefix):
            name = name[len(prefix):]
    return name


def lookup(lock, configured):
    """Find the lock entry for a container's configured image (tag or pinned form)."""
    if configured in lock:
        return lock[configured]
    for pinned in lock.values():
        if pinned == configured:
            return pinned
    return None


def assert_running(lock, containers):
    """Deployment-time check. `containers` lists {name, configured, repo_digests}.

    Every running container must use an image in the lock, and the image it runs
    must carry the locked registry digest. Returns a record for archiving.
    """
    if not containers:
        raise ValueError("no running containers to verify")
    records, problems = [], []
    for c in containers:
        pinned = lookup(lock, c["configured"])
        if pinned is None:
            problems.append(f"{c['name']}: image {c['configured']} not in lock")
            continue
        want_repo = short_repository(pinned.rpartition("@")[0])
        want = digest_of(pinned)
        have = {(short_repository(r.rpartition("@")[0]), digest_of(r)) for r in c["repo_digests"]}
        ok = (want_repo, want) in have
        records.append({"container": c["name"], "configured": c["configured"], "locked": pinned,
                        "repo_digests": sorted(c["repo_digests"]), "match": ok})
        if not ok:
            problems.append(f"{c['name']}: running image digests {sorted(c['repo_digests'])} do not include {pinned}")
    if problems:
        raise ValueError("deployment does not match image lock: " + "; ".join(problems))
    return records


def docker_containers(run=subprocess.run):
    ids = run(["docker", "ps", "-q"], capture_output=True, text=True, check=True).stdout.split()
    out = []
    for cid in ids:
        info = json.loads(run(["docker", "inspect", cid], capture_output=True, text=True, check=True).stdout)[0]
        image = json.loads(run(["docker", "image", "inspect", info["Image"]], capture_output=True, text=True,
                               check=True).stdout)[0]
        out.append({"name": info["Name"].lstrip("/"), "configured": info["Config"]["Image"],
                    "repo_digests": image.get("RepoDigests") or []})
    return out


def render_override(lock, services):
    """Compose override that replaces each service's image with its locked digest.

    `services` maps service name -> configured image (from `docker compose config`).
    """
    out, missing = {}, []
    for name, image in sorted(services.items()):
        pinned = lookup(lock, image)
        if pinned is None:
            missing.append(f"{name}: {image}")
        else:
            out[name] = {"image": pinned}
    if missing:
        raise ValueError("services without a locked image: " + "; ".join(missing))
    return {"services": out}


def enumerate_images(sources, run=subprocess.run):
    """All images named by the source spec, deduplicated, in sorted order."""
    images = set(sources.get("direct", []))
    for entry in sources.get("compose", []):
        env = {**os.environ, **entry.get("env", {})}
        out = run(["docker", "compose", *entry["args"], "config", "--images"], capture_output=True,
                  text=True, check=True, env=env).stdout
        images |= {line.strip() for line in out.splitlines() if line.strip()}
    if not images:
        raise ValueError("no images enumerated")
    return sorted(images)


def compose_services(compose_args, run=subprocess.run):
    config = json.loads(run(["docker", "compose", *compose_args, "config", "--format", "json"],
                            capture_output=True, text=True, check=True).stdout)
    return {name: svc["image"] for name, svc in config.get("services", {}).items() if svc.get("image")}


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    lk = sub.add_parser("lock", help="resolve tags to registry digests (needs docker buildx)")
    lk.add_argument("images", type=Path, help="JSON array of fully resolved image references")
    lk.add_argument("output", type=Path)
    vf = sub.add_parser("verify", help="check that a lock covers an image list with valid digests")
    vf.add_argument("images", type=Path)
    vf.add_argument("lock", type=Path)
    ov = sub.add_parser("render-override", help="write a compose override pinning every service")
    ov.add_argument("lock", type=Path)
    ov.add_argument("output", type=Path)
    ov.add_argument("compose_args", nargs=argparse.REMAINDER, help="arguments after -- for docker compose")
    en = sub.add_parser("enumerate", help="list images from environments/image-sources.json")
    en.add_argument("sources", type=Path)
    en.add_argument("output", type=Path)
    ar = sub.add_parser("assert-running", help="assert running containers use locked digests")
    ar.add_argument("lock", type=Path)
    ar.add_argument("record", type=Path)
    a = p.parse_args()
    if a.cmd in ("lock", "verify"):
        images = json.loads(a.images.read_text())
        if not isinstance(images, list) or not all(isinstance(i, str) for i in images):
            p.error("expected JSON string array")
    if a.cmd == "lock":
        lock = lock_images(images)
        validate_lock(images, lock)
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(lock, indent=2) + "\n")
    elif a.cmd == "verify":
        validate_lock(images, json.loads(a.lock.read_text()))
    elif a.cmd == "enumerate":
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(enumerate_images(json.loads(a.sources.read_text())), indent=2) + "\n")
    elif a.cmd == "render-override":
        args = a.compose_args[1:] if a.compose_args[:1] == ["--"] else a.compose_args
        override = render_override(json.loads(a.lock.read_text()), compose_services(args))
        a.output.write_text(json.dumps(override, indent=2) + "\n")
    else:
        records = assert_running(json.loads(a.lock.read_text()), docker_containers())
        a.record.parent.mkdir(parents=True, exist_ok=True)
        a.record.write_text(json.dumps(records, indent=2) + "\n")


if __name__ == "__main__":
    main()
