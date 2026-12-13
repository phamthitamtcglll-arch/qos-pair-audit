"""Cross-check all reliability and durability combinations, then capture a real topic."""
import itertools
import json
import subprocess
import time

import rclpy
from rclpy.qos import (QoSProfile, QoSCompatibility, ReliabilityPolicy,
                       DurabilityPolicy, LivelinessPolicy, qos_check_compatible)
from std_msgs.msg import String

from qospairs import compare


def profile(r, d):
    return QoSProfile(depth=5, reliability=r, durability=d, liveliness=LivelinessPolicy.AUTOMATIC)


def fields(q):
    return {"Topic type": "std_msgs/msg/String", "Reliability": q.reliability.name,
            "Durability": q.durability.name, "Liveliness": "AUTOMATIC",
            "Deadline": "Infinite", "Liveliness lease duration": "Infinite"}


profiles = [profile(r, d) for r in (ReliabilityPolicy.BEST_EFFORT, ReliabilityPolicy.RELIABLE)
            for d in (DurabilityPolicy.VOLATILE, DurabilityPolicy.TRANSIENT_LOCAL)]
rclpy.init()
node = rclpy.create_node("test_pair_profiles")
try:
    for pub, sub in itertools.product(profiles, repeat=2):
        reference, reason = qos_check_compatible(pub, sub)
        status = compare(fields(pub), fields(sub))["status"]
        assert reference != QoSCompatibility.WARNING, reason
        assert (reference == QoSCompatibility.ERROR) == (status == "incompatible"), reason
    print("16 policy pairs matched rclpy")
    topic = "/qos_audit_probe"
    node.create_publisher(String, topic, profiles[0])
    node.create_subscription(String, topic, lambda msg: None, profiles[2])
    for _ in range(8):
        time.sleep(1)
        raw = subprocess.run(["ros2", "topic", "info", topic, "-v"], capture_output=True, text=True)
        if raw.returncode or "Publisher count: 1" not in raw.stdout or "Subscription count: 1" not in raw.stdout:
            continue
        p = subprocess.run(["qos-pairs", "-", "--json"], input=raw.stdout, capture_output=True, text=True)
        assert p.returncode == 1, (p.stderr, p.stdout)
        report = json.loads(p.stdout)
        assert report["pairs"][0]["blocking"] == ["Reliability"], report
        print("Detected the expected live mismatch", report["counts"])
        break
    else:
        raise RuntimeError("topic endpoints not discovered")
finally:
    node.destroy_node()
    rclpy.shutdown()
