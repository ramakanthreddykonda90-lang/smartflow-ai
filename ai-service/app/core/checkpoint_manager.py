"""
checkpoint_manager.py
=====================
Manages DQN model checkpoint saving and loading.
Checkpoints are stored as PyTorch state dicts in the MODEL_DIR directory.
"""

import json
import logging
import ntpath
import os
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_MODEL_DIR = Path(__file__).parent.parent.parent.parent / "checkpoints"


class CheckpointManager:
    """Save and load DQN checkpoints."""

    def __init__(self, model_dir: Optional[str] = None):
        self.model_dir = Path(model_dir or os.environ.get("MODEL_DIR", str(DEFAULT_MODEL_DIR)))
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.metadata_file = self.model_dir / "checkpoint_meta.json"

    def checkpoint_exists(self) -> bool:
        """Return True if a saved checkpoint exists."""
        return self.latest_path() is not None

    def get_metadata(self) -> Optional[dict]:
        """Return parsed checkpoint metadata dict if available and file exists."""
        if not self.metadata_file.exists():
            return None
        try:
            meta = json.loads(self.metadata_file.read_text(encoding="utf-8"))
            raw_latest = str(meta.get("latest", "") or "")
            if not raw_latest:
                return None

            path = Path(raw_latest)
            if not path.is_absolute():
                candidate = self.model_dir / path
                if candidate.exists():
                    path = candidate
            if not path.exists():
                # Handle cross-OS paths (e.g. Windows path in JSON read inside Linux Docker)
                fallback = self.model_dir / ntpath.basename(raw_latest)
                if fallback.exists():
                    path = fallback

            if path.exists():
                meta["latest"] = str(path)
                meta["exists"] = True
                meta["file_name"] = path.name
                meta["size_bytes"] = path.stat().st_size
                return meta
        except Exception as e:
            logger.warning("Failed to read checkpoint metadata: %s", e)
        return None

    def latest_path(self) -> Optional[str]:
        """Return path to the latest checkpoint, or None."""
        meta = self.get_metadata()
        return meta.get("latest") if meta else None

    def save(self, agent, episode: int, reward: float) -> str:
        """
        Save the DQN agent state dict.

        Args:
            agent: DQNAgent instance with .policy_net
            episode: Current training episode number
            reward:  Best episode reward so far

        Returns:
            Path to the saved checkpoint file.
        """
        import torch

        ckpt_path = self.model_dir / f"dqn_ep{episode:05d}.pt"
        torch.save(
            {
                "episode": episode,
                "reward": reward,
                "policy_net": agent.policy_net.state_dict(),
                "target_net": agent.target_net.state_dict(),
                "optimizer": agent.optimizer.state_dict(),
                "epsilon": agent.epsilon,
            },
            ckpt_path,
        )

        # Store portable filename in metadata so checkpoints resolve across Windows and Linux Docker
        meta = {"latest": ckpt_path.name, "episode": episode, "reward": reward}
        self.metadata_file.write_text(json.dumps(meta, indent=2))
        logger.info("Checkpoint saved: %s", ckpt_path)
        return str(ckpt_path)

    def load(self, agent, path: Optional[str] = None) -> dict:
        """
        Load checkpoint into the agent.

        Args:
            agent: DQNAgent instance
            path:  Specific path to load, or None to use latest.

        Returns:
            Checkpoint metadata dict.

        Raises:
            FileNotFoundError: if no checkpoint is available.
            RuntimeError: if loading fails.
        """
        import torch

        ckpt_path = path or self.latest_path()
        if not ckpt_path:
            raise FileNotFoundError("No DQN checkpoint found. Train the agent first.")

        ckpt_path = Path(ckpt_path)
        if not ckpt_path.exists():
            raise FileNotFoundError(f"Checkpoint not found: {ckpt_path}")

        try:
            ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
            agent.policy_net.load_state_dict(ckpt["policy_net"])
            agent.target_net.load_state_dict(ckpt["target_net"])
            agent.optimizer.load_state_dict(ckpt["optimizer"])
            agent.epsilon = ckpt.get("epsilon", 0.01)
            logger.info("Checkpoint loaded: %s (episode %d)", ckpt_path, ckpt.get("episode", 0))
            return ckpt
        except Exception as e:
            raise RuntimeError(f"Failed to load checkpoint {ckpt_path}: {e}") from e
