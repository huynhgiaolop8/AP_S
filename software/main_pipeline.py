"""Headless CLI Data Processing & RS485 Gateway Runner (No GUI)."""

import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Dict

import yaml

from software.cloud.cloud_client import SmartRoomCloudClient
from software.gateway.fusion_engine import MultiRxFusionEngine
from software.gateway.rx_reader import RS485MasterPoller, SimulatedRxPoller


def load_config(config_path: Path) -> dict:
    with config_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_pipeline(config_path: Path, simulate: bool = False, max_cycles: int = 0) -> None:
    cfg = load_config(config_path)
    rx_cfg = cfg["rx_nodes"]
    rx_ids = [int(n["id"]) for n in rx_cfg]
    thresholds: Dict[int, float] = {int(n["id"]): float(n["motion_threshold"]) for n in rx_cfg}
    zone_names: Dict[int, str] = {int(n["id"]): str(n["zone"]) for n in rx_cfg}

    fusion = MultiRxFusionEngine(
        persistence_seconds=float(cfg["fusion"]["persistence_seconds"]),
        empty_hold_seconds=float(cfg["fusion"]["empty_hold_seconds"]),
    )
    cloud = SmartRoomCloudClient(
        broker_host=str(cfg["cloud"]["broker_host"]),
        broker_port=int(cfg["cloud"]["broker_port"]),
        enabled=bool(cfg["cloud"]["enabled"]),
    )

    use_sim = simulate or (cfg["transport"]["type"] == "simulate")
    poller = None
    if use_sim:
        poller = SimulatedRxPoller()
    else:
        poller = RS485MasterPoller(
            port=str(cfg["transport"]["serial_port"]),
            baudrate=int(cfg["transport"]["baudrate"]),
            reply_timeout_ms=int(cfg["transport"]["reply_timeout_ms"]),
        )
        poller.open()

    log_dir = Path("data/experiments")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"isac_session_{int(time.time())}.csv"

    last_occupied = None
    cycle = 0
    start_mono = time.monotonic()
    poll_interval_s = float(cfg["transport"]["poll_interval_ms"]) / 1000.0

    try:
        with log_file.open("w", newline="", encoding="utf-8") as fp:
            writer = csv.writer(fp)
            writer.writerow([
                "utc_iso", "elapsed_s", "online_rx", "room_occupied", "active_zone_rx_id",
                "max_motion_score", "best_beam_state", "comm_mean_snr_db", "comm_mean_prr",
            ])

            while max_cycles == 0 or cycle < max_cycles:
                now = time.monotonic()
                utc_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                packets = poller.poll_all(rx_ids)
                decision = fusion.update(packets, thresholds, now)

                zone_label = (
                    f"Rx{decision.active_zone_rx_id} ({zone_names.get(decision.active_zone_rx_id, '')})"
                    if decision.active_zone_rx_id is not None
                    else "None"
                )
                print(
                    f"[Cycle {cycle:04d}] Online={decision.rx_online_count}/{len(rx_ids)} | "
                    f"SENSING: occupied={decision.room_occupied} score={decision.max_motion_score:.3f} "
                    f"zone={zone_label} beam={decision.best_beam_state} | "
                    f"COMM: snr={decision.comm_mean_snr_db:.1f}dB prr={decision.comm_mean_prr:.2%}"
                )

                writer.writerow([
                    utc_iso,
                    round(now - start_mono, 3),
                    decision.rx_online_count,
                    int(decision.room_occupied),
                    decision.active_zone_rx_id or 0,
                    round(decision.max_motion_score, 4),
                    decision.best_beam_state if decision.best_beam_state is not None else -1,
                    round(decision.comm_mean_snr_db, 2),
                    round(decision.comm_mean_prr, 4),
                ])

                if decision.room_occupied != last_occupied:
                    cloud.publish_room_state(decision.room_occupied, decision.active_zone_rx_id)
                    last_occupied = decision.room_occupied

                cycle += 1
                time.sleep(poll_interval_s)
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        if isinstance(poller, RS485MasterPoller):
            poller.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Headless ISAC Dual-Mode RS485 Pipeline")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("software/config/system_config.yaml"),
        help="Path to system_config.yaml",
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Run with simulated Rx data instead of opening RS485 COM port",
    )
    parser.add_argument(
        "--cycles",
        type=int,
        default=0,
        help="Number of polling cycles to run (0 = run continuously)",
    )
    args = parser.parse_args()
    run_pipeline(args.config, simulate=args.simulate, max_cycles=args.cycles)
