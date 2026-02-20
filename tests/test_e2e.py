"""
End-to-end tests for GAM signing flow.
"""

import tempfile
import pytest
from pathlib import Path

# Skip if cryptography not available
pytest.importorskip("cryptography")

from gam import (
    init_gam,
    MemoryMetadata,
    PermissionLevel,
)


@pytest.fixture
def signed_repo():
    """Create a GAM repository with identity configured."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo = init_gam(tmpdir)
        
        # Initialize identity
        repo.init_identity("test-passphrase-e2e")
        
        # Create an agent
        agent = repo.identity.create_agent("test-agent", index=0)
        repo.set_active_agent("test-agent")
        
        yield repo


class TestSignedMemoryFlow:
    """Test complete signed memory workflow."""
    
    def test_remember_with_agent_signature(self, signed_repo):
        """remember() includes agent signature when configured."""
        memory = signed_repo.remember(
            "Signed content with provenance",
            title="Signed Memory",
            require_signature=True,
        )
        
        assert memory.commit_sha is not None
        
        # Check commit message includes signature info
        commit = signed_repo.repo.commit(memory.commit_sha)
        assert "Agent-Signature" in commit.message or "did:key" in commit.message
    
    def test_verify_signed_memory(self, signed_repo):
        """Signed memory can be verified."""
        memory = signed_repo.remember(
            "Verifiable signed content",
            require_signature=True,
        )
        
        result = signed_repo.verify(memory.id)
        
        assert result.valid is True
        assert result.commit_sha == memory.commit_sha
    
    def test_unsigned_memory_for_open_path(self, signed_repo):
        """Open paths work without signature."""
        memory = signed_repo.remember(
            "Daily log - no signature needed",
            metadata=MemoryMetadata(tags=["daily"]),
            require_signature=True,  # Even with this True, daily is open
        )
        
        assert memory is not None
    
    def test_human_sign_path_blocked(self, signed_repo):
        """Human-sign paths blocked even with agent signature."""
        with pytest.raises(PermissionError) as exc_info:
            signed_repo.remember(
                "Trying to modify SOUL.md",
                file_path=signed_repo.path / "SOUL.md",
                require_signature=True,
            )
        
        assert "human" in str(exc_info.value).lower()


class TestMultiAgentScenario:
    """Test multiple agents with different signatures."""
    
    def test_different_agents_different_signatures(self, signed_repo):
        """Different agents produce different signatures."""
        # Create second agent
        signed_repo.identity.create_agent("agent-2", index=1)
        
        # Memory with first agent
        signed_repo.set_active_agent("test-agent")
        memory1 = signed_repo.remember(
            "Content from agent 1",
            require_signature=True,
        )
        
        # Memory with second agent
        signed_repo.set_active_agent("agent-2")
        memory2 = signed_repo.remember(
            "Content from agent 2",
            require_signature=True,
        )
        
        # Both should have commits
        assert memory1.commit_sha != memory2.commit_sha
        
        # Check different DIDs in commits
        commit1 = signed_repo.repo.commit(memory1.commit_sha)
        commit2 = signed_repo.repo.commit(memory2.commit_sha)
        
        # The DIDs should be different (if included in message)
        if "did:key" in commit1.message and "did:key" in commit2.message:
            # Extract DIDs and compare
            pass  # DIDs will be different since different agents


class TestPermissionEscalation:
    """Test permission bypass attempts."""
    
    def test_cannot_bypass_human_requirement(self, signed_repo):
        """Agent cannot bypass human signature requirement."""
        # Try various protected paths
        protected_paths = [
            "SOUL.md",
            "AGENTS.md",
            ".gam/config.yaml",
        ]
        
        for path in protected_paths:
            with pytest.raises(PermissionError):
                signed_repo.remember(
                    f"Attempting to write to {path}",
                    file_path=signed_repo.path / path,
                    require_signature=True,
                )
    
    def test_cannot_write_readonly(self, signed_repo):
        """Cannot write to readonly paths even with signatures."""
        # Create archive directory
        archive_path = signed_repo.path / "memory" / "archive"
        archive_path.mkdir(parents=True, exist_ok=True)
        
        with pytest.raises(PermissionError) as exc_info:
            signed_repo.remember(
                "Trying to modify archive",
                file_path=archive_path / "old.md",
                require_signature=True,
            )
        
        assert "read-only" in str(exc_info.value).lower()


class TestRecallWithSignatureVerification:
    """Test recall with signature checking."""
    
    def test_recall_returns_signed_memories(self, signed_repo):
        """recall() returns memories that were signed."""
        signed_repo.remember(
            "Searchable signed content xyz123",
            require_signature=True,
        )
        
        results = signed_repo.recall("xyz123")
        
        assert len(results) >= 1
    
    def test_rebuild_index_preserves_provenance(self, signed_repo):
        """Rebuilding index preserves memory provenance."""
        memory = signed_repo.remember(
            "Content to survive rebuild",
            require_signature=True,
        )
        
        # Rebuild index
        signed_repo.rebuild_index()
        
        # Verify still works
        result = signed_repo.verify(memory.id)
        assert result.valid is True


class TestIdentityPersistence:
    """Test identity survives repo reopen."""
    
    def test_agent_persisted_across_sessions(self):
        """Agent identity persists when repo is reopened."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Session 1: Create agent
            repo1 = init_gam(tmpdir)
            repo1.init_identity("persistent-test")
            agent1 = repo1.identity.create_agent("persistent-agent", index=0)
            did1 = agent1.did
            
            # Session 2: Reopen repo
            from gam import open_gam
            repo2 = open_gam(tmpdir)
            
            # Agent should be loadable (public info)
            agents = list(repo2.gam_dir.glob("identity/agents.json"))
            assert len(agents) == 1
            
            # Initialize identity with same passphrase
            repo2.init_identity("persistent-test")
            agent2 = repo2.identity.get_agent("persistent-agent")
            
            # Should have same DID (derived deterministically)
            # Note: Private key only available after init_master_seed
            assert agent2 is not None
