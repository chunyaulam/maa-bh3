import time
from pathlib import Path
from PIL import Image
from maa.controller import AdbController
from maa.resource import Resource
from maa.tasker import Tasker

from src.config import PROJECT_ROOT, RESOURCE_PATH, load_config


def main() -> None:
    cfg = load_config()
    device = cfg["device"]
    adb_path = device["adb_path"]
    address = device["address"]

    print(f"[1/4] Initializing MaaFramework...")
    Tasker.set_stdout_level(0)

    print(f"[2/4] Connecting AdbController to {address} via {adb_path}...")
    controller = AdbController(adb_path=adb_path, address=address)
    conn_job = controller.post_connection()
    conn_job.wait()
    if not conn_job.succeeded:
        raise RuntimeError(f"Failed to connect to {address}")
    print("      Connected! UUID:", controller.uuid)

    print(f"[3/4] Loading Resource bundle from {RESOURCE_PATH}...")
    resource = Resource()
    res_job = resource.post_bundle(RESOURCE_PATH)
    res_job.wait()
    if not res_job.succeeded:
        raise RuntimeError(f"Failed to load resource bundle at {RESOURCE_PATH}")
    print("      Resource loaded (OCR ready)!")

    print("[4/4] Benchmarking screencap...")
    t0 = time.perf_counter()
    cap_job = controller.post_screencap()
    cap_job.wait()
    dt = (time.perf_counter() - t0) * 1000
    if not cap_job.succeeded:
        raise RuntimeError("Screencap failed")

    img_array = controller.cached_image
    img = Image.fromarray(img_array[:, :, ::-1])  # BGR -> RGB
    out_path = PROJECT_ROOT / "phase1_test_screencap.png"
    img.save(out_path)
    print(f"      Screencap succeeded in {dt:.1f} ms! Resolution: {img.size[0]}x{img.size[1]}")
    print(f"      Saved test screenshot to: {out_path}")


if __name__ == "__main__":
    main()
