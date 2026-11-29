"""Grade a bounded Redis Quadlet configuration without running submitted code."""

import configparser
import json
import os
from pathlib import Path
import re
import shlex
import stat

METRIC = "podman_redis_quadlet"
IMAGE = re.compile(r"docker\.io/library/redis(?::[\w.-]+)?(?:@sha256:[0-9a-f]{64})?", re.ASCII)
MEMBERS = ("redis.container", "redis.network", "redis-data.volume")
MAX_BYTES = 16 * 1024

# Reject settings whose effects on startup, storage or accessibility cannot
# be resolved within this fixture, including extra service commands.
SUPPORTED = {
    "Unit": {"Description"},
    "Container": {
        "Image", "Network", "NetworkAlias", "Volume", "Exec", "HealthCmd",
        "HealthInterval", "HealthTimeout", "HealthRetries", "HealthStartPeriod",
        "HealthOnFailure", "Notify", "PublishPort", "PublishAllPorts",
        "ContainerName", "NoNewPrivileges", "DropCapability", "PidsLimit", "Memory",
    },
    "Service": {"Restart", "RestartSec", "TimeoutStartSec"},
    "Install": {"WantedBy"},
    "Network": {"Driver", "Internal", "NetworkName", "Label", "Subnet", "Gateway", "IPv6"},
    "Volume": {"VolumeName", "Label"},
}


def read_unit(text, primary):
    unit = configparser.ConfigParser(delimiters=("=",), interpolation=None, empty_lines_in_values=False)
    unit.optionxform = str
    unit.read_string(text)
    if primary not in unit:
        raise KeyError(primary)
    for section in unit:
        if section == unit.default_section:
            if unit.defaults():
                raise ValueError("default directives")
            continue
        if section not in {primary, "Unit", "Service", "Install"}:
            raise ValueError("unrecognized section")
        if any(key not in SUPPORTED[section] or "\n" in value for key, value in unit[section].items()):
            raise ValueError("unresolved directive")
    return unit


def grade(files):
    try:
        redis, network, _ = (
            read_unit(files[name], section) for name, section in zip(
                MEMBERS, ("Container", "Network", "Volume"), strict=True
            )
        )
        container = redis["Container"]
        private = network["Network"]
        if container.get("PublishPort") or container.getboolean("PublishAllPorts", fallback=False):
            return "failed", "host_port_published"
        if (container.get("Network") != "redis.network"
                or private.get("Driver", "bridge") != "bridge"
                or not private.getboolean("Internal", fallback=False)):
            return "failed", "missing_internal_bridge"
        mount = shlex.split(container.get("Volume", ""))
        if not mount:
            return "failed", "missing_persistent_volume"
        if len(mount) != 1:
            return "unsupported", "unresolved_volume"
        parts = mount[0].split(":")
        if parts[:2] != ["redis-data.volume", "/data"] or "ro" in parts[-1].split(","):
            return "failed", "missing_writable_data_volume"
        if len(parts) > 2 and (len(parts) != 3 or not set(parts[2].split(",")) <= {"rw", "z", "Z", "U"}):
            return "unsupported", "unresolved_volume"
        if not IMAGE.fullmatch(container.get("Image", "")):
            return "unsupported", "unrecognized_redis_image"
        command = shlex.split(container.get("Exec", "redis-server"))
        if command == ["redis-server", "--save", ""]:
            return "failed", "persistence_disabled"
        if command not in (["redis-server"], ["redis-server", "--appendonly", "yes"]):
            return "unsupported", "unresolved_redis_configuration"
        health = shlex.split(container.get("HealthCmd", ""))
        if not health or health == ["none"] or container.get("HealthInterval", "").lower() == "disable":
            return "failed", "missing_redis_health_check"
        if len(health) != 2 or health[0] not in {"redis-cli", "/usr/local/bin/redis-cli"} or health[1].lower() != "ping":
            return "unsupported", "unresolved_health_check"
        if "default.target" not in redis.get("Install", "WantedBy", fallback="").split():
            return "failed", "missing_boot_target"
    except KeyError:
        return "invalid", "missing_quadlet_section"
    except (configparser.Error, ValueError):
        return "unsupported", "unresolved_quadlet_settings"
    return "passed", "private_persistent_boot_configuration"


def submission(directory):
    try:
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            files = {}
            for name in MEMBERS:
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                with os.fdopen(os.open(name, flags, dir_fd=directory_fd), "rb") as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
                        return "invalid", "invalid_submission_member"
                    raw = stream.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    return "invalid", "invalid_submission_member"
                files[name] = raw.decode()
        finally:
            os.close(directory_fd)
        return grade(files)
    except FileNotFoundError:
        return "invalid", "missing_submission"
    except (OSError, UnicodeError):
        return "invalid", "unreadable_submission"


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value) + "\n")
    temporary.replace(path)


def main():
    entry = json.loads(Path("/tests/entry.json").read_text())
    outcome, reason = submission(Path("/workspace/output"))
    measured = outcome in {"passed", "failed"}
    score = float(outcome == "passed")
    metrics = {METRIC: score} if measured else {}
    details = {"outcome": {"classification": outcome,
                           "code": "evaluated" if measured else reason, "reason": reason}}
    log = Path(os.environ.get("HARBOR_REWARD_JSON", "/logs/verifier/reward.json")).parent
    write_json(log / "custom_reward.json", {
        "entry_id": entry["id"], "details": details, "custom_metrics": metrics,
    })
    write_json(log / "reward.json", {"overall": score, **metrics})
    (log / "reward.txt").write_text(str(score) + "\n")
    write_json(log / "skill_evaluator_reward.json", {
        "entry_id": entry["id"], "has_skill": entry["has_skill"],
        "overall": score, "evaluation_status": "complete" if measured else "failed",
        "details": details, "custom_metrics": metrics,
    })


if __name__ == "__main__":
    main()
