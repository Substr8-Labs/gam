"""
GAM CLI - Git-Native Agent Memory Command Line Interface

Usage:
    gam init [path]           Initialize GAM repository
    gam remember <content>    Store a new memory
    gam recall <query>        Search memories
    gam verify <id>           Verify memory provenance
    gam forget <id>           Delete a memory
    gam status                Show repository status
"""

import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.markdown import Markdown

from .core import (
    GAMRepository,
    MemoryMetadata,
    init_gam,
    open_gam,
)

console = Console()


def find_repo(path: Optional[str] = None) -> GAMRepository:
    """Find and open GAM repository."""
    search = Path(path) if path else Path.cwd()
    
    # Walk up to find .gam directory
    current = search.resolve()
    while current != current.parent:
        if (current / ".gam").exists():
            return open_gam(current)
        current = current.parent
    
    # Check if current dir is a git repo we can init
    if (search / ".git").exists():
        return init_gam(search)
    
    console.print("[red]Not a GAM repository (no .gam found)[/red]")
    console.print("Run 'gam init' to initialize.")
    sys.exit(1)


@click.group()
@click.version_option(version="0.1.0")
def main():
    """GAM - Git-Native Agent Memory"""
    pass


@main.command()
@click.argument("path", default=".", required=False)
def init(path: str):
    """Initialize a GAM repository."""
    target = Path(path).resolve()
    
    if (target / ".gam").exists():
        console.print(f"[yellow]GAM already initialized at {target}[/yellow]")
        return
    
    try:
        repo = init_gam(target)
        console.print(f"[green]✓ GAM initialized at {target}[/green]")
        console.print(f"  Config: {repo.gam_dir / 'config.yaml'}")
    except Exception as e:
        console.print(f"[red]Failed to initialize: {e}[/red]")
        sys.exit(1)


@main.command()
@click.argument("content")
@click.option("--title", "-t", help="Memory title")
@click.option("--source", "-s", 
              type=click.Choice(["conversation", "observation", "user", "inferred", "import"]),
              default="user", help="Source type")
@click.option("--confidence", "-c",
              type=click.Choice(["high", "medium", "low"]),
              default="medium", help="Confidence level")
@click.option("--classification",
              type=click.Choice(["private", "shared", "public"]),
              default="private", help="Classification")
@click.option("--tag", "-T", multiple=True, help="Tags (can be repeated)")
@click.option("--related", "-r", multiple=True, help="Related paths (can be repeated)")
@click.option("--permanent", is_flag=True, help="Mark as decay-exempt")
def remember(
    content: str,
    title: Optional[str],
    source: str,
    confidence: str,
    classification: str,
    tag: tuple,
    related: tuple,
    permanent: bool,
):
    """Store a new memory."""
    repo = find_repo()
    
    metadata = MemoryMetadata(
        source=source,
        confidence=confidence,
        classification=classification,
        tags=list(tag),
        related=list(related),
        decay_exempt=permanent,
    )
    
    try:
        memory = repo.remember(content, title=title, metadata=metadata)
        
        console.print(Panel(
            f"[green]Memory stored successfully[/green]\n\n"
            f"ID: [cyan]{memory.id}[/cyan]\n"
            f"File: {memory.file_path}\n"
            f"Commit: [dim]{memory.commit_sha[:8]}[/dim]",
            title="✓ Remembered"
        ))
    except Exception as e:
        console.print(f"[red]Failed to remember: {e}[/red]")
        sys.exit(1)


@main.command()
@click.argument("query")
@click.option("--limit", "-n", default=10, help="Maximum results")
@click.option("--classification",
              type=click.Choice(["private", "shared", "public"]),
              help="Filter by classification")
@click.option("--verbose", "-v", is_flag=True, help="Show full content")
@click.option("--semantic", "-s", is_flag=True, help="Use semantic (embedding) search")
def recall(query: str, limit: int, classification: Optional[str], verbose: bool, semantic: bool):
    """Search memories."""
    repo = find_repo()
    
    try:
        if semantic:
            results = repo.recall_semantic(query, limit=limit, classification=classification)
        else:
            results = repo.recall(query, limit=limit, classification=classification)
        
        if not results:
            console.print("[yellow]No memories found matching query.[/yellow]")
            return
        
        table = Table(title=f"Memories matching: {query}")
        table.add_column("ID", style="cyan", no_wrap=True)
        table.add_column("File", style="dim")
        table.add_column("Content", max_width=60)
        table.add_column("Source", style="green")
        table.add_column("Created", style="blue")
        
        for mem in results:
            content_preview = mem.content[:100].replace("\n", " ")
            if len(mem.content) > 100:
                content_preview += "..."
            
            table.add_row(
                mem.id[-12:],  # Last 12 chars for readability
                mem.file_path,
                content_preview if not verbose else mem.content[:200],
                mem.metadata.source,
                mem.created_at.strftime("%Y-%m-%d"),
            )
        
        console.print(table)
        console.print(f"\n[dim]Found {len(results)} memories[/dim]")
        
    except Exception as e:
        console.print(f"[red]Failed to recall: {e}[/red]")
        sys.exit(1)


@main.command()
@click.argument("memory_id")
def verify(memory_id: str):
    """Verify memory provenance."""
    repo = find_repo()
    
    try:
        result = repo.verify(memory_id)
        
        if result.valid:
            lineage_str = " → ".join(result.lineage[:5])
            if len(result.lineage) > 5:
                lineage_str += f" ... (+{len(result.lineage) - 5} more)"
            
            console.print(Panel(
                f"[green]Memory verified[/green]\n\n"
                f"Commit: [cyan]{result.commit_sha[:8]}[/cyan]\n"
                f"Author: {result.author}\n"
                f"Timestamp: {result.timestamp}\n"
                f"Signature: {'✓ Valid' if result.signature_valid else '○ Not signed'}\n"
                f"Lineage: [dim]{lineage_str}[/dim]",
                title="✓ Verified"
            ))
        else:
            console.print(Panel(
                f"[red]Verification failed[/red]\n\n"
                f"Reason: {result.reason}",
                title="✗ Invalid"
            ))
            
    except Exception as e:
        console.print(f"[red]Verification error: {e}[/red]")
        sys.exit(1)


@main.command()
@click.argument("memory_id")
@click.option("--reason", "-r", default="User requested", help="Reason for deletion")
@click.option("--hard", is_flag=True, help="Rewrite history (for PII)")
@click.confirmation_option(prompt="Are you sure you want to forget this memory?")
def forget(memory_id: str, reason: str, hard: bool):
    """Delete a memory."""
    repo = find_repo()
    
    try:
        success = repo.forget(memory_id, reason=reason, hard=hard)
        
        if success:
            console.print(f"[green]✓ Memory {memory_id} forgotten[/green]")
        else:
            console.print(f"[yellow]Memory {memory_id} not found[/yellow]")
            
    except NotImplementedError as e:
        console.print(f"[yellow]{e}[/yellow]")
    except Exception as e:
        console.print(f"[red]Failed to forget: {e}[/red]")
        sys.exit(1)


@main.command()
def status():
    """Show GAM repository status."""
    repo = find_repo()
    
    # Count memories
    memory_count = 0
    file_count = 0
    for pattern in ["MEMORY.md", "memory/**/*.md"]:
        for file_path in repo.path.glob(pattern):
            if ".gam" in str(file_path):
                continue
            file_count += 1
            memories = repo._parse_memory_file(file_path)
            memory_count += len(memories)
    
    # Git status
    git_status = "clean" if not repo.repo.is_dirty() else "dirty"
    branch = repo.repo.active_branch.name
    
    # Recent commits
    recent = list(repo.repo.iter_commits(max_count=3))
    
    console.print(Panel(
        f"[cyan]GAM Repository Status[/cyan]\n\n"
        f"Path: {repo.path}\n"
        f"Branch: {branch} ({git_status})\n"
        f"Memories: {memory_count} in {file_count} files\n\n"
        f"[dim]Recent commits:[/dim]",
        title="📦 GAM"
    ))
    
    for commit in recent:
        console.print(f"  [dim]{commit.hexsha[:8]}[/dim] {commit.message.split(chr(10))[0]}")


@main.command()
@click.option("--semantic", "-s", is_flag=True, help="Use semantic (embedding) search")
def reindex():
    """Rebuild all indexes from memory files."""
    repo = find_repo()
    
    try:
        count = repo.rebuild_index()
        console.print(f"[green]✓ Indexed {count} memories[/green]")
    except Exception as e:
        console.print(f"[red]Failed to reindex: {e}[/red]")
        sys.exit(1)


@main.command()
@click.argument("memory_id")
def show(memory_id: str):
    """Show a specific memory."""
    repo = find_repo()
    
    # Find the memory
    for pattern in ["MEMORY.md", "memory/**/*.md"]:
        for file_path in repo.path.glob(pattern):
            if ".gam" in str(file_path):
                continue
            memories = repo._parse_memory_file(file_path)
            for mem in memories:
                if mem.id == memory_id or mem.id.endswith(memory_id):
                    console.print(Panel(
                        Markdown(mem.content),
                        title=f"Memory: {mem.id}",
                        subtitle=f"{mem.file_path} | {mem.metadata.source} | {mem.metadata.confidence}"
                    ))
                    return
    
    console.print(f"[yellow]Memory {memory_id} not found[/yellow]")


if __name__ == "__main__":
    main()
