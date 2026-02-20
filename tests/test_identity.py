"""
Tests for GAM identity and cryptographic signing.
"""

import tempfile
import pytest
from pathlib import Path

# Skip tests if cryptography not available
pytest.importorskip("cryptography")

from gam import (
    init_gam,
    IdentityManager,
    AgentIdentity,
    create_did_key,
    verify_agent_signature,
    HAS_CRYPTO,
)
from gam.identity import (
    generate_seed_from_passphrase,
    derive_key_from_path,
)


@pytest.fixture
def identity_manager():
    """Create an identity manager with initialized seed."""
    with tempfile.TemporaryDirectory() as tmpdir:
        gam_dir = Path(tmpdir) / ".gam"
        gam_dir.mkdir(parents=True)
        
        manager = IdentityManager(gam_dir)
        manager.init_master_seed("test-passphrase-12345")
        yield manager


class TestSeedDerivation:
    """Test BIP-32 key derivation."""
    
    def test_seed_generation_deterministic(self):
        """Same passphrase generates same seed."""
        seed1 = generate_seed_from_passphrase("my-secret")
        seed2 = generate_seed_from_passphrase("my-secret")
        
        assert seed1 == seed2
        assert len(seed1) == 64
    
    def test_different_passphrases_different_seeds(self):
        """Different passphrases generate different seeds."""
        seed1 = generate_seed_from_passphrase("passphrase-one")
        seed2 = generate_seed_from_passphrase("passphrase-two")
        
        assert seed1 != seed2
    
    def test_key_derivation_path(self):
        """Key derivation follows BIP-32 path."""
        seed = generate_seed_from_passphrase("test-seed")
        
        key1, _ = derive_key_from_path(seed, "m/44'/0'/0'/0")
        key2, _ = derive_key_from_path(seed, "m/44'/0'/0'/1")
        
        assert key1 != key2
        assert len(key1) == 32
    
    def test_same_path_same_key(self):
        """Same seed + path = same key."""
        seed = generate_seed_from_passphrase("consistent-seed")
        
        key1, _ = derive_key_from_path(seed, "m/44'/0'/0'/0")
        key2, _ = derive_key_from_path(seed, "m/44'/0'/0'/0")
        
        assert key1 == key2


class TestAgentIdentity:
    """Test agent identity creation and operations."""
    
    def test_create_agent(self, identity_manager):
        """Creating agent generates DID and keys."""
        agent = identity_manager.create_agent("test-agent", index=0)
        
        assert agent.name == "test-agent"
        assert agent.did.startswith("did:key:z")
        assert len(agent.public_key) == 32
        assert len(agent.private_key) == 32
    
    def test_different_agents_different_keys(self, identity_manager):
        """Different agent indices generate different keys."""
        agent1 = identity_manager.create_agent("agent-1", index=0)
        agent2 = identity_manager.create_agent("agent-2", index=1)
        
        assert agent1.did != agent2.did
        assert agent1.public_key != agent2.public_key
    
    def test_same_index_same_key(self, identity_manager):
        """Same index always generates same key."""
        agent1 = identity_manager.create_agent("agent-a", index=5)
        
        # Create new manager with same passphrase
        with tempfile.TemporaryDirectory() as tmpdir:
            gam_dir = Path(tmpdir) / ".gam"
            gam_dir.mkdir(parents=True)
            
            manager2 = IdentityManager(gam_dir)
            manager2.init_master_seed("test-passphrase-12345")
            agent2 = manager2.create_agent("agent-b", index=5)
        
        assert agent1.did == agent2.did
    
    def test_agent_signing(self, identity_manager):
        """Agent can sign and verify messages."""
        agent = identity_manager.create_agent("signer", index=0)
        
        message = b"Hello, World!"
        signature = agent.sign(message)
        
        assert len(signature) == 64
        assert agent.verify(message, signature) is True
    
    def test_signature_verification_fails_wrong_message(self, identity_manager):
        """Verification fails for wrong message."""
        agent = identity_manager.create_agent("signer", index=0)
        
        signature = agent.sign(b"Original message")
        
        assert agent.verify(b"Different message", signature) is False
    
    def test_get_agent(self, identity_manager):
        """Can retrieve agent by name."""
        identity_manager.create_agent("my-agent", index=0)
        
        retrieved = identity_manager.get_agent("my-agent")
        
        assert retrieved is not None
        assert retrieved.name == "my-agent"
    
    def test_list_agents(self, identity_manager):
        """Can list all agents."""
        identity_manager.create_agent("agent-1", index=0)
        identity_manager.create_agent("agent-2", index=1)
        
        agents = identity_manager.list_agents()
        
        assert len(agents) >= 2
        names = [a.name for a in agents]
        assert "agent-1" in names
        assert "agent-2" in names


class TestDIDKey:
    """Test did:key generation."""
    
    def test_did_key_format(self, identity_manager):
        """DID follows did:key:z format."""
        agent = identity_manager.create_agent("did-test", index=0)
        
        assert agent.did.startswith("did:key:z")
        assert len(agent.did) > 20
    
    def test_did_from_public_key(self, identity_manager):
        """Can create DID directly from public key."""
        agent = identity_manager.create_agent("pk-test", index=0)
        
        did = create_did_key(agent.public_key)
        
        assert did == agent.did


class TestSignatureVerification:
    """Test cross-agent signature verification."""
    
    def test_verify_agent_signature_valid(self, identity_manager):
        """verify_agent_signature returns True for valid signature."""
        agent = identity_manager.create_agent("verifier", index=0)
        
        message = b"Signed content"
        signature = agent.sign(message)
        
        result = verify_agent_signature(
            did=agent.did,
            message=message,
            signature=signature,
            public_key=agent.public_key,
        )
        
        assert result is True
    
    def test_verify_agent_signature_wrong_did(self, identity_manager):
        """verify_agent_signature fails if DID doesn't match key."""
        agent = identity_manager.create_agent("verifier", index=0)
        
        message = b"Signed content"
        signature = agent.sign(message)
        
        result = verify_agent_signature(
            did="did:key:z6MkWRONG",  # Wrong DID
            message=message,
            signature=signature,
            public_key=agent.public_key,
        )
        
        assert result is False


class TestIdentitySerialization:
    """Test identity persistence."""
    
    def test_agent_to_dict(self, identity_manager):
        """Agent can be serialized to dict."""
        agent = identity_manager.create_agent("serialize-test", index=0)
        
        data = agent.to_dict()
        
        assert data["name"] == "serialize-test"
        assert data["did"] == agent.did
        assert "public_key" in data
        # Private key should NOT be in serialized form
        assert "private_key" not in data or data.get("private_key") is None
    
    def test_agents_persisted(self, identity_manager):
        """Agents are persisted to disk."""
        identity_manager.create_agent("persisted", index=0)
        
        agents_file = identity_manager.identity_dir / "agents.json"
        assert agents_file.exists()
        
        import json
        with open(agents_file) as f:
            data = json.load(f)
        
        assert "persisted" in data.get("agents", {})
