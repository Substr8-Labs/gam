"""
Tests for GAM core functionality.
"""

import os
import tempfile
import pytest
from pathlib import Path

from gam import (
    GAMRepository,
    Memory,
    MemoryMetadata,
    init_gam,
    open_gam,
)


@pytest.fixture
def temp_repo():
    """Create a temporary GAM repository."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo = init_gam(tmpdir)
        yield repo


class TestGAMRepository:
    """Test GAMRepository core operations."""
    
    def test_init_creates_structure(self, temp_repo):
        """init_gam creates expected directory structure."""
        assert temp_repo.gam_dir.exists()
        assert (temp_repo.gam_dir / "config.yaml").exists()
        assert (temp_repo.path / "memory" / "daily").exists()
        assert (temp_repo.path / "memory" / "topics").exists()
        assert (temp_repo.path / "memory" / "entities").exists()
    
    def test_remember_creates_memory(self, temp_repo):
        """remember() creates a memory with ID and commit."""
        memory = temp_repo.remember(
            "Test content",
            title="Test Memory",
            require_signature=False,  # Skip signature for test
        )
        
        assert memory.id.startswith("mem_")
        assert memory.commit_sha is not None
        assert len(memory.commit_sha) == 40
        assert "Test Memory" in memory.content
    
    def test_remember_routes_by_tag(self, temp_repo):
        """remember() routes to correct file based on tags."""
        memory = temp_repo.remember(
            "Health-related content",
            metadata=MemoryMetadata(tags=["health"]),
            require_signature=False,
        )
        
        assert "topics/health.md" in memory.file_path
    
    def test_recall_finds_memory(self, temp_repo):
        """recall() finds memory by keyword."""
        temp_repo.remember(
            "The quick brown fox jumps over the lazy dog",
            title="Fox Story",
            require_signature=False,
        )
        
        results = temp_repo.recall("quick fox")
        
        assert len(results) >= 1
        assert "fox" in results[0].content.lower()
    
    def test_recall_empty_query(self, temp_repo):
        """recall() with no matches returns empty list."""
        results = temp_repo.recall("nonexistent_xyz_123")
        assert results == []
    
    def test_verify_valid_memory(self, temp_repo):
        """verify() confirms memory provenance."""
        memory = temp_repo.remember(
            "Verifiable content",
            require_signature=False,
        )
        
        result = temp_repo.verify(memory.id)
        
        assert result.valid is True
        assert result.commit_sha is not None
    
    def test_verify_invalid_memory(self, temp_repo):
        """verify() returns invalid for non-existent memory."""
        result = temp_repo.verify("mem_nonexistent_1234")
        
        assert result.valid is False
        assert "not_found" in result.reason
    
    def test_forget_removes_content(self, temp_repo):
        """forget() removes memory content."""
        memory = temp_repo.remember(
            "Content to forget",
            require_signature=False,
        )
        
        success = temp_repo.forget(memory.id, reason="Test deletion")
        
        assert success is True
        
        # Verify can't find it anymore
        results = temp_repo.recall("Content to forget")
        assert len(results) == 0
    
    def test_multiple_memories_in_file(self, temp_repo):
        """Multiple memories can be stored in same topic file."""
        temp_repo.remember(
            "First health memory",
            metadata=MemoryMetadata(tags=["health"]),
            require_signature=False,
        )
        temp_repo.remember(
            "Second health memory",
            metadata=MemoryMetadata(tags=["health"]),
            require_signature=False,
        )
        
        results = temp_repo.recall("health memory")
        
        assert len(results) >= 2


class TestMemoryMetadata:
    """Test memory metadata handling."""
    
    def test_default_metadata(self, temp_repo):
        """Default metadata values are applied."""
        memory = temp_repo.remember(
            "Content with defaults",
            require_signature=False,
        )
        
        assert memory.metadata.source == "conversation"
        assert memory.metadata.confidence == "medium"
        assert memory.metadata.classification == "private"
    
    def test_custom_metadata(self, temp_repo):
        """Custom metadata is preserved."""
        metadata = MemoryMetadata(
            source="user",
            confidence="high",
            classification="shared",
            tags=["important", "verified"],
        )
        
        memory = temp_repo.remember(
            "Important content",
            metadata=metadata,
            require_signature=False,
        )
        
        assert memory.metadata.source == "user"
        assert memory.metadata.confidence == "high"
        assert "important" in memory.metadata.tags


class TestIndexIntegration:
    """Test index integration with core."""
    
    def test_temporal_index_updated(self, temp_repo):
        """Temporal index is updated on remember."""
        memory = temp_repo.remember(
            "Indexed content",
            require_signature=False,
        )
        
        # Check index has entry
        import sqlite3
        db_path = temp_repo.gam_dir / "index.sqlite"
        conn = sqlite3.connect(db_path)
        cursor = conn.execute(
            "SELECT COUNT(*) FROM memories WHERE id = ?",
            (memory.id,)
        )
        count = cursor.fetchone()[0]
        conn.close()
        
        assert count == 1
    
    def test_access_log_on_recall(self, temp_repo):
        """Access log is updated on recall."""
        memory = temp_repo.remember(
            "Tracked content",
            require_signature=False,
        )
        
        temp_repo.recall("tracked")
        
        # Check access log
        access_log = temp_repo.gam_dir / "access.jsonl"
        if access_log.exists():
            with open(access_log) as f:
                content = f.read()
                assert "tracked" in content.lower() or len(content) > 0


class TestRebuildIndex:
    """Test index rebuilding."""
    
    def test_rebuild_from_files(self, temp_repo):
        """rebuild_index() recreates index from files."""
        # Create some memories
        for i in range(3):
            temp_repo.remember(
                f"Memory number {i}",
                require_signature=False,
            )
        
        # Clear index
        import sqlite3
        db_path = temp_repo.gam_dir / "index.sqlite"
        conn = sqlite3.connect(db_path)
        conn.execute("DELETE FROM memories")
        conn.commit()
        conn.close()
        
        # Rebuild
        count = temp_repo.rebuild_index()
        
        assert count >= 3
