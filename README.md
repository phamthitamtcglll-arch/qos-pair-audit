# qos-pair-audit

One ROS 2 subscriber gets data from a recorder but misses a sensor publishing on the same topic. Which endpoint is incompatible? Feed a single saved `ros2 topic info -v` capture into this offline Python CLI. Inspect each publisher → subscription pair and preview a change without editing a live graph.

[Try the four ROS 2 checks in Colab](https://colab.research.google.com/github/phamthitamtcglll-arch/diffdrive-motion-tests/blob/main/docs/ros2-checks.ipynb) · [Notebook source](https://github.com/phamthitamtcglll-arch/diffdrive-motion-tests/blob/main/docs/ros2-checks.ipynb)

*Chạy thử cả bốn công cụ bằng dữ liệu mẫu, không cần cài ROS.*

## Chạy nhanh · Tiếng Việt

Từ thư mục repo dùng Python 3.10 trở lên. Không cần ROS để đọc tệp. Ví dụ thứ hai cố ý có một cặp không tương thích nên trả mã 1. Cột preview chỉ cho thấy điều gì có thể thay đổi khi bên nhận chấp nhận BEST_EFFORT. Công cụ không thay đổi thiết lập ROS.

```sh
python -m pip install .
qos-pairs examples/matched.txt
qos-pairs examples/mixed.txt --names --try-reliability BEST_EFFORT
```

Trên máy ROS 2, lưu một topic bằng `ros2 topic info /scan -v > scan.txt`, rồi chạy `qos-pairs scan.txt --json`. Nếu số endpoint không khớp, hãy chụp lại khi các nút đã được phát hiện đầy đủ. Không chia sẻ bản ghi gốc chứa tên nút hoặc GID.

## Quickstart · English

Use a clean Python 3.10+ environment in this checkout. The CLI has no runtime dependencies outside the standard library.

```sh
python -m pip install .
qos-pairs examples/matched.txt --json
python -m unittest discover -s tests -v
```

On a ROS 2 machine, run `ros2 topic info /scan -v | qos-pairs -`. You can also transfer the UTF-8 capture to an offline machine. One file must contain one topic only. P1, P2 and S1 refer to endpoint order within their respective groups. GIDs are omitted. Node names require `--names`. Inspect reports before sharing.

In the synthetic mixed fixture, P1 offers BEST_EFFORT while S1 requests RELIABLE. P2 can satisfy S1, but S1 is volatile and can miss retained messages. Run `qos-pairs examples/mixed.txt --try-reliability BEST_EFFORT --json` to see both the original decision and a scenario for all subscriptions. A weaker reliability request may permit loss. Do not use it as a universal fix. The scenario never affects the original exit code.

| Exit | Interpretation |
|---|---|
| 0 | All pairs pass the modeled checks. Notes may still flag retained-data loss. |
| 1 | At least one known blocker, even if another pair connects. |
| 2 | Malformed capture, inconsistent counts or no pair to check. |
| 3 | No known blocker, but at least one unresolved comparison. |

## Scope and evidence

The [ROS 2 request/offered model](https://github.com/ros2/ros2_documentation/blob/rolling/source/ROS-Framework/interfaces/topics/About-Quality-of-Service-Settings.rst) is directional. A publisher must offer at least the requested reliability, durability and liveliness kind. Its deadline and liveliness lease must be no longer than requested. The parser supports English Jazzy text with positive integer nanoseconds or Infinite. Missing, default, zero and unknown values are unresolved. Different type names block a match. Different reported RIHS01 hashes require investigation. The tool does not validate type schemas or predict delivery, queue overflow, network reachability or middleware-specific behavior. History, depth and lifespan are not treated as matching rules.

The [rosbag2 discovery discussion](https://github.com/ros2/rosbag2/issues/967) illustrates how missed retained data differs from an outright mismatch. [ros2doctor](https://index.ros.org/p/ros2doctor/) checks live systems. This CLI focuses on a saved single-topic capture and offline what-if analysis. The Jazzy CI job compares 16 reliability/durability combinations with `rclpy.qos.qos_check_compatible` and checks an actual topic capture. It does not test all RMW vendors.

[Contributing](CONTRIBUTING.md) · [MIT](LICENSE) covers the original implementation and synthetic examples. ROS 2 is a separate integration test dependency.
