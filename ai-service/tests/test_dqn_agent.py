"""
Unit tests for DQNAgent, ReplayBuffer, and Q-network.
"""
import numpy as np
import pytest
import torch

from agent.dqn_agent import DQNAgent, DQNConfig, ReplayBuffer, build_q_network


def test_build_q_network():
    net = build_q_network(state_size=17, action_size=2, hidden_layers=[64, 32])
    assert net is not None

    # Test forward pass
    dummy_input = torch.randn(4, 17)
    out = net(dummy_input)
    assert out.shape == (4, 2)


def test_replay_buffer_push_and_sample():
    buf = ReplayBuffer(capacity=100, seed=42)
    assert len(buf) == 0
    assert not buf.is_ready

    # Push 70 transitions
    for i in range(70):
        s = np.zeros(17, dtype=np.float32)
        ns = np.ones(17, dtype=np.float32)
        buf.push(state=s, action=i % 2, reward=float(i), next_state=ns, done=False)

    assert len(buf) == 70
    assert buf.is_ready

    # Sample batch
    states, actions, rewards, next_states, dones = buf.sample(32)
    assert states.shape == (32, 17)
    assert actions.shape == (32,)
    assert rewards.shape == (32,)
    assert next_states.shape == (32, 17)
    assert dones.shape == (32,)


def test_dqn_agent_action_selection():
    config = DQNConfig(state_size=17, action_size=2, seed=42)
    agent = DQNAgent(config)

    dummy_state = np.zeros(17, dtype=np.float32)

    # In evaluation mode (training=False), output must be valid action [0, 1]
    action = agent.select_action(dummy_state, training=False)
    assert action in (0, 1)


def test_dqn_agent_train_step():
    config = DQNConfig(state_size=17, action_size=2, batch_size=16, seed=42)
    agent = DQNAgent(config)

    # Before buffer is ready, train_step returns None
    assert agent.train_step() is None

    # Populate buffer
    for i in range(80):
        s = np.random.rand(17).astype(np.float32)
        ns = np.random.rand(17).astype(np.float32)
        agent.store_transition(s, i % 2, -0.5, ns, False)

    # After buffer is ready, train_step returns a float loss
    loss = agent.train_step()
    assert loss is not None
    assert isinstance(loss, float)
    assert loss >= 0.0


def test_dqn_agent_epsilon_decay():
    config = DQNConfig(epsilon_start=1.0, epsilon_decay=0.9, epsilon_end=0.1)
    agent = DQNAgent(config)

    initial_eps = agent.epsilon
    agent.decay_epsilon()
    assert agent.epsilon == pytest.approx(0.9)
    assert agent.epsilon < initial_eps
