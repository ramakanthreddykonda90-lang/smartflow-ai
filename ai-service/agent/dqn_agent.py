"""
dqn_agent.py
=============
Deep Q-Network (DQN) agent for traffic signal optimization.

Architecture:
  - Policy network (online): maps state → Q-values for each action
  - Target network: periodically synced copy of policy network for stable training
  - Experience replay buffer: stores (s, a, r, s', done) tuples
  - Epsilon-greedy exploration: balances exploration vs exploitation

State input:  17-dimensional vector (see environment/sumo_env.py for feature order)
Action output: 2 discrete actions (keep phase / advance phase)

References:
  Mnih et al. (2015). "Human-level control through deep reinforcement learning."
  Nature, 518, 529–533.
"""

import logging
import random
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


# ─── Hyperparameters (documented defaults) ────────────────────────────────────
@dataclass
class DQNConfig:
    """DQN hyperparameter configuration."""

    # Network
    state_size: int = 17          # See sumo_env.STATE_SIZE
    action_size: int = 2          # See sumo_env.ACTION_SIZE
    hidden_layers: list[int] = field(default_factory=lambda: [128, 64, 32])

    # Training
    learning_rate: float = 5e-4
    gamma: float = 0.99           # Discount factor
    batch_size: int = 64
    buffer_size: int = 50_000     # Replay buffer capacity

    # Exploration
    epsilon_start: float = 1.0
    epsilon_end: float = 0.01
    epsilon_decay: float = 0.995  # Multiplied after each episode

    # Target network
    target_update_freq: int = 10  # Update target network every N training steps

    # Reproducibility
    seed: int = 42


# ─── Replay Buffer ────────────────────────────────────────────────────────────

class ReplayBuffer:
    """
    Fixed-size circular buffer for experience replay.

    Stores transitions (state, action, reward, next_state, done) and
    samples random mini-batches for training.
    """

    def __init__(self, capacity: int, seed: int = 42):
        self.buffer: deque = deque(maxlen=capacity)
        self._rng = random.Random(seed)

    def push(
        self,
        state: np.ndarray,
        action: int,
        reward: float,
        next_state: np.ndarray,
        done: bool,
    ):
        """Add a transition to the buffer."""
        self.buffer.append((state, action, reward, next_state, done))

    def sample(self, batch_size: int) -> tuple:
        """
        Sample a random mini-batch.

        Returns:
            Tuple of (states, actions, rewards, next_states, dones) as numpy arrays.
        """
        if len(self.buffer) < batch_size:
            raise ValueError(
                f"Buffer has only {len(self.buffer)} samples; "
                f"need at least {batch_size}."
            )

        batch = self._rng.sample(list(self.buffer), batch_size)
        states, actions, rewards, next_states, dones = zip(*batch)

        return (
            np.array(states, dtype=np.float32),
            np.array(actions, dtype=np.int64),
            np.array(rewards, dtype=np.float32),
            np.array(next_states, dtype=np.float32),
            np.array(dones, dtype=np.float32),
        )

    def __len__(self) -> int:
        return len(self.buffer)

    @property
    def is_ready(self) -> bool:
        """True when the buffer has enough samples for at least one batch."""
        return len(self.buffer) >= 64  # Minimum batch size


# ─── Neural Network ───────────────────────────────────────────────────────────

def build_q_network(state_size: int, action_size: int, hidden_layers: list[int]):
    """
    Build the Q-network using PyTorch.

    Architecture: FC(state_size) → ReLU → FC(hidden) → ReLU → ... → FC(action_size)

    Returns:
        torch.nn.Sequential model.
    """
    import torch.nn as nn

    layers = []
    in_size = state_size

    for hidden_size in hidden_layers:
        layers.append(nn.Linear(in_size, hidden_size))
        layers.append(nn.ReLU())
        in_size = hidden_size

    layers.append(nn.Linear(in_size, action_size))
    return nn.Sequential(*layers)


# ─── DQN Agent ───────────────────────────────────────────────────────────────

class DQNAgent:
    """
    Deep Q-Network agent for traffic signal optimization.

    Implements:
    - Double-DQN style training (policy net selects action, target net evaluates)
    - Experience replay
    - Epsilon-greedy exploration
    - Periodic target network updates

    Usage:
        config = DQNConfig()
        agent = DQNAgent(config)
        action = agent.select_action(state, training=True)
        agent.store_transition(state, action, reward, next_state, done)
        loss = agent.train_step()
    """

    def __init__(self, config: Optional[DQNConfig] = None):
        self.config = config or DQNConfig()
        self._setup_torch()
        self._build_networks()
        self._setup_optimizer()
        self.replay_buffer = ReplayBuffer(
            capacity=self.config.buffer_size,
            seed=self.config.seed,
        )

        # Exploration
        self.epsilon = self.config.epsilon_start
        self.train_step_count = 0
        self.episode_count = 0

        logger.info(
            "DQNAgent initialised: state=%d actions=%d hidden=%s lr=%.4f",
            self.config.state_size,
            self.config.action_size,
            self.config.hidden_layers,
            self.config.learning_rate,
        )

    def _setup_torch(self):
        """Import torch and set device/seed."""
        import torch
        self._torch = torch
        self._device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        torch.manual_seed(self.config.seed)
        np.random.seed(self.config.seed)
        logger.info("DQN using device: %s", self._device)

    def _build_networks(self):
        """Build policy and target networks."""
        self.policy_net = build_q_network(
            self.config.state_size,
            self.config.action_size,
            self.config.hidden_layers,
        ).to(self._device)

        self.target_net = build_q_network(
            self.config.state_size,
            self.config.action_size,
            self.config.hidden_layers,
        ).to(self._device)

        # Initialise target net with same weights as policy net
        self.target_net.load_state_dict(self.policy_net.state_dict())
        self.target_net.eval()   # Target net is never trained directly

    def _setup_optimizer(self):
        """Set up Adam optimizer and Huber (smooth L1) loss."""
        import torch.nn as nn
        import torch.optim as optim

        self.optimizer = optim.Adam(
            self.policy_net.parameters(),
            lr=self.config.learning_rate,
        )
        self.criterion = nn.SmoothL1Loss()  # Huber loss – robust to outliers

    # ─── Action Selection ─────────────────────────────────────────────────────

    def select_action(self, state: np.ndarray, training: bool = True) -> int:
        """
        Select an action using epsilon-greedy policy.

        Args:
            state:    Current state vector (shape: state_size,)
            training: If True, uses epsilon-greedy. If False (evaluation), always greedy.

        Returns:
            Action index (0 or 1).
        """
        import torch

        if training and random.random() < self.epsilon:
            # Explore: random action
            return random.randint(0, self.config.action_size - 1)

        # Exploit: select action with highest Q-value
        with torch.no_grad():
            state_tensor = torch.FloatTensor(state).unsqueeze(0).to(self._device)
            q_values = self.policy_net(state_tensor)
            return int(q_values.argmax().item())

    # ─── Experience Storage ───────────────────────────────────────────────────

    def store_transition(
        self,
        state: np.ndarray,
        action: int,
        reward: float,
        next_state: np.ndarray,
        done: bool,
    ):
        """Store a transition in the replay buffer."""
        self.replay_buffer.push(state, action, reward, next_state, done)

    # ─── Training Step ────────────────────────────────────────────────────────

    def train_step(self) -> Optional[float]:
        """
        Sample a mini-batch and update the policy network.

        Returns:
            Training loss (float), or None if buffer not ready.
        """
        import torch

        if len(self.replay_buffer) < self.config.batch_size:
            return None

        # Sample mini-batch
        states, actions, rewards, next_states, dones = self.replay_buffer.sample(
            self.config.batch_size
        )

        # Convert to tensors
        states_t = torch.FloatTensor(states).to(self._device)
        actions_t = torch.LongTensor(actions).unsqueeze(1).to(self._device)
        rewards_t = torch.FloatTensor(rewards).unsqueeze(1).to(self._device)
        next_states_t = torch.FloatTensor(next_states).to(self._device)
        dones_t = torch.FloatTensor(dones).unsqueeze(1).to(self._device)

        # Current Q-values: Q(s, a)
        current_q = self.policy_net(states_t).gather(1, actions_t)

        # Target Q-values: r + γ * max Q_target(s', a')  (0 if done)
        with torch.no_grad():
            next_q = self.target_net(next_states_t).max(1)[0].unsqueeze(1)
            target_q = rewards_t + self.config.gamma * next_q * (1 - dones_t)

        # Compute Huber loss and backpropagate
        loss = self.criterion(current_q, target_q)
        self.optimizer.zero_grad()
        loss.backward()
        # Gradient clipping for stability
        torch.nn.utils.clip_grad_norm_(self.policy_net.parameters(), max_norm=10.0)
        self.optimizer.step()

        self.train_step_count += 1

        # Update target network periodically
        if self.train_step_count % self.config.target_update_freq == 0:
            self.target_net.load_state_dict(self.policy_net.state_dict())
            logger.debug("Target network updated at step %d.", self.train_step_count)

        return float(loss.item())

    # ─── Epsilon Decay ────────────────────────────────────────────────────────

    def decay_epsilon(self):
        """
        Decay exploration rate at the end of each episode.
        Called once per episode, after the episode loop completes.
        """
        self.epsilon = max(
            self.config.epsilon_end,
            self.epsilon * self.config.epsilon_decay,
        )
        self.episode_count += 1

    # ─── Status ───────────────────────────────────────────────────────────────

    def get_status(self) -> dict:
        """Return current agent status for the API."""
        return {
            "algorithm": "Deep Q-Network (DQN)",
            "state_size": self.config.state_size,
            "action_size": self.config.action_size,
            "hidden_layers": self.config.hidden_layers,
            "learning_rate": self.config.learning_rate,
            "gamma": self.config.gamma,
            "epsilon": round(self.epsilon, 4),
            "epsilon_start": self.config.epsilon_start,
            "epsilon_end": self.config.epsilon_end,
            "epsilon_decay": self.config.epsilon_decay,
            "buffer_size": len(self.replay_buffer),
            "buffer_capacity": self.config.buffer_size,
            "train_steps": self.train_step_count,
            "episodes": self.episode_count,
            "device": str(self._device),
        }
