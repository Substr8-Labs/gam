"""
Tests for GAM permissions and W^X enforcement.
"""

import tempfile
import pytest
from pathlib import Path

from gam import (
    init_gam,
    PermissionLevel,
    PermissionConfig,
    PermissionManager,
    PathPolicy,
    MemoryMetadata,
)


@pytest.fixture
def temp_repo():
    """Create a temporary GAM repository."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo = init_gam(tmpdir)
        yield repo


@pytest.fixture
def permission_manager():
    """Create a permission manager with default config."""
    with tempfile.TemporaryDirectory() as tmpdir:
        gam_dir = Path(tmpdir) / ".gam"
        gam_dir.mkdir(parents=True)
        
        manager = PermissionManager(gam_dir)
        yield manager


class TestPermissionLevels:
    """Test permission level semantics."""
    
    def test_soul_requires_human(self, permission_manager):
        """SOUL.md requires human signature."""
        perm = permission_manager.config.get_permission("SOUL.md")
        assert perm == PermissionLevel.HUMAN_SIGN
    
    def test_agents_requires_human(self, permission_manager):
        """AGENTS.md requires human signature."""
        perm = permission_manager.config.get_permission("AGENTS.md")
        assert perm == PermissionLevel.HUMAN_SIGN
    
    def test_memory_requires_agent(self, permission_manager):
        """MEMORY.md requires agent signature."""
        perm = permission_manager.config.get_permission("MEMORY.md")
        assert perm == PermissionLevel.AGENT_SIGN
    
    def test_daily_is_open(self, permission_manager):
        """memory/daily/* is open."""
        perm = permission_manager.config.get_permission("memory/daily/2026-02-19.md")
        assert perm == PermissionLevel.OPEN
    
    def test_topics_require_agent(self, permission_manager):
        """memory/topics/* requires agent signature."""
        perm = permission_manager.config.get_permission("memory/topics/health.md")
        assert perm == PermissionLevel.AGENT_SIGN
    
    def test_archive_is_readonly(self, permission_manager):
        """memory/archive/* is read-only."""
        perm = permission_manager.config.get_permission("memory/archive/2025/old.md")
        assert perm == PermissionLevel.READONLY
    
    def test_identity_requires_human(self, permission_manager):
        """Identity files require human signature."""
        perm = permission_manager.config.get_permission(".gam/identity/agents.json")
        assert perm == PermissionLevel.HUMAN_SIGN


class TestPermissionChecks:
    """Test permission checking methods."""
    
    def test_requires_human_signature(self, permission_manager):
        """requires_human_signature() returns True for protected paths."""
        assert permission_manager.config.requires_human_signature("SOUL.md") is True
        assert permission_manager.config.requires_human_signature("memory/daily/test.md") is False
    
    def test_requires_agent_signature(self, permission_manager):
        """requires_agent_signature() returns True for signed paths."""
        assert permission_manager.config.requires_agent_signature("MEMORY.md") is True
        assert permission_manager.config.requires_agent_signature("SOUL.md") is True  # Human includes agent
        assert permission_manager.config.requires_agent_signature("memory/daily/test.md") is False
    
    def test_is_writable(self, permission_manager):
        """is_writable() returns False for readonly paths."""
        assert permission_manager.config.is_writable("memory/archive/old.md") is False
        assert permission_manager.config.is_writable("memory/topics/new.md") is True
        assert permission_manager.config.is_writable("memory/daily/today.md") is True


class TestWritePermissionCheck:
    """Test full write permission checking."""
    
    def test_open_path_allows_write(self, permission_manager):
        """Open paths allow writes without signatures."""
        allowed, reason = permission_manager.check_write_permission(
            "memory/daily/2026-02-19.md",
            has_agent_signature=False,
            has_human_signature=False,
        )
        
        assert allowed is True
        assert "open" in reason.lower()
    
    def test_readonly_blocks_write(self, permission_manager):
        """Readonly paths block all writes."""
        allowed, reason = permission_manager.check_write_permission(
            "memory/archive/old.md",
            has_human_signature=True,  # Even with signature
        )
        
        assert allowed is False
        assert "read-only" in reason.lower()
    
    def test_human_sign_requires_human(self, permission_manager):
        """Human-sign paths require human signature."""
        allowed, reason = permission_manager.check_write_permission(
            "SOUL.md",
            has_agent_signature=True,
            has_human_signature=False,
        )
        
        assert allowed is False
        assert "human" in reason.lower()
    
    def test_human_sign_allows_with_signature(self, permission_manager):
        """Human-sign paths allow writes with human signature."""
        allowed, reason = permission_manager.check_write_permission(
            "SOUL.md",
            has_human_signature=True,
        )
        
        assert allowed is True
    
    def test_agent_sign_requires_signature(self, permission_manager):
        """Agent-sign paths require some signature."""
        allowed, reason = permission_manager.check_write_permission(
            "MEMORY.md",
            has_agent_signature=False,
            has_human_signature=False,
        )
        
        assert allowed is False
    
    def test_agent_sign_allows_agent(self, permission_manager):
        """Agent-sign paths allow agent signature."""
        allowed, reason = permission_manager.check_write_permission(
            "MEMORY.md",
            has_agent_signature=True,
        )
        
        assert allowed is True
    
    def test_agent_sign_allows_human(self, permission_manager):
        """Agent-sign paths also allow human signature."""
        allowed, reason = permission_manager.check_write_permission(
            "memory/topics/health.md",
            has_human_signature=True,
        )
        
        assert allowed is True


class TestPolicyManagement:
    """Test adding and removing policies."""
    
    def test_add_policy(self, permission_manager):
        """Can add a new policy."""
        permission_manager.add_policy(
            "secrets/*",
            PermissionLevel.HUMAN_SIGN,
            "Secrets require human approval",
        )
        
        perm = permission_manager.config.get_permission("secrets/api_key.txt")
        assert perm == PermissionLevel.HUMAN_SIGN
    
    def test_add_policy_takes_priority(self, permission_manager):
        """New policies take priority over existing."""
        # Default: memory/daily/* is OPEN
        assert permission_manager.config.get_permission("memory/daily/special.md") == PermissionLevel.OPEN
        
        # Add stricter policy
        permission_manager.add_policy(
            "memory/daily/special.md",
            PermissionLevel.HUMAN_SIGN,
            "Special file needs approval",
        )
        
        # Now requires human
        assert permission_manager.config.get_permission("memory/daily/special.md") == PermissionLevel.HUMAN_SIGN
    
    def test_remove_policy(self, permission_manager):
        """Can remove a policy."""
        permission_manager.add_policy("temp/*", PermissionLevel.READONLY, "Temporary")
        
        success = permission_manager.remove_policy("temp/*")
        
        assert success is True
    
    def test_remove_nonexistent_policy(self, permission_manager):
        """Removing nonexistent policy returns False."""
        success = permission_manager.remove_policy("nonexistent/*")
        assert success is False
    
    def test_get_hitl_paths(self, permission_manager):
        """get_hitl_paths() returns human-required policies."""
        hitl = permission_manager.get_hitl_paths()
        
        patterns = [p.pattern for p in hitl]
        assert "SOUL.md" in patterns
        assert "AGENTS.md" in patterns


class TestPermissionEnforcement:
    """Test permission enforcement in repository operations."""
    
    def test_remember_blocked_without_signature(self, temp_repo):
        """remember() raises PermissionError for unsigned writes."""
        with pytest.raises(PermissionError) as exc_info:
            temp_repo.remember(
                "Trying to write to MEMORY.md",
                file_path=temp_repo.path / "MEMORY.md",
                require_signature=True,
            )
        
        assert "signature" in str(exc_info.value).lower()
    
    def test_remember_allowed_open_path(self, temp_repo):
        """remember() succeeds for open paths without signature."""
        # Daily logs are open
        memory = temp_repo.remember(
            "Daily log entry",
            metadata=MemoryMetadata(tags=["daily"]),
            require_signature=True,  # Still True, but path is open
        )
        
        assert memory is not None
    
    def test_remember_allowed_with_signature_disabled(self, temp_repo):
        """remember() succeeds when require_signature=False."""
        memory = temp_repo.remember(
            "Content for protected path",
            file_path=temp_repo.path / "MEMORY.md",
            require_signature=False,
        )
        
        assert memory is not None


class TestPolicySerialization:
    """Test policy config persistence."""
    
    def test_config_to_dict(self, permission_manager):
        """Config serializes to dict."""
        data = permission_manager.config.to_dict()
        
        assert "default_permission" in data
        assert "policies" in data
        assert isinstance(data["policies"], list)
    
    def test_config_from_dict(self):
        """Config deserializes from dict."""
        data = {
            "default_permission": "agent",
            "policies": [
                {"pattern": "test/*", "permission": "human", "description": "Test"},
            ],
        }
        
        config = PermissionConfig.from_dict(data)
        
        assert config.default_permission == PermissionLevel.AGENT_SIGN
        assert len(config.policies) == 1
        assert config.policies[0].pattern == "test/*"
    
    def test_policy_persisted_to_file(self, permission_manager):
        """Policies are saved to YAML file."""
        permission_manager.add_policy("new/*", PermissionLevel.READONLY, "New policy")
        
        config_path = permission_manager.config_path
        assert config_path.exists()
        
        import yaml
        with open(config_path) as f:
            data = yaml.safe_load(f)
        
        patterns = [p["pattern"] for p in data.get("policies", [])]
        assert "new/*" in patterns
