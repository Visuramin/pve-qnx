"""Separate the source budget from the cost of recording a proof."""
from . import project
from .field import require, pack

BATCH = 512
MAX_ROWS = 4096
STREAM = 640000
MAX_JOBS = 128 + 3
SOURCE_FILES = 512
FIXED = 11
RECORD_FILES = FIXED + SOURCE_FILES + 2 * MAX_JOBS
METADATA = 64 * 1024**2


def capacity(build, calls, rows):
    jobs = (1 << calls if calls <= 6 else 128) + 3
    units = len(build['database'])
    sources = len(build['files'])
    require(1 <= sources <= SOURCE_FILES and 1 <= units <= 64, 'Reduce project size before execution.')
    require(1 <= len(rows) <= MAX_ROWS, 'Supply 1–4096 unique cases.')
    require(len(pack(rows)) <= METADATA, 'Shorten expected outputs before executing.')
    # Upper estimate includes two platforms and object command, relative header
    # inventory, and preprocessing hashes. Refuse oversized declarations early.
    size = 2 * jobs * (4096 + sum(2048 + 3*len(pack(u)) for u in build['database']))
    require(size <= METADATA, 'Build receipt estimate exceeds 64 MiB. Split the target before running.')
    return dict(source_files=sources, units=units, max_jobs=jobs, estimated_build_bytes=size,
                max_record_files=sources+FIXED+2*jobs, record_limit=RECORD_FILES,
                partitions=(len(rows)+BATCH-1)//BATCH, rows=len(rows), stream_bytes_per_partition=STREAM)


def inventory(root):
    # The original tree is checked separately with the source budget.
    big = {name:METADATA for name in ('rows.json','builds.json','files.json','inputs')}
    for f in root.glob('*.txt'):
        if f.name.startswith(('linux-', 'qnx-')):
            big[f.name] = STREAM * (MAX_ROWS//BATCH)
    require(root.is_dir() and not root.is_symlink(), "Select a regular evidence directory.")
    index={}
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink(), "Use regular evidence files only.")
        if path.is_dir():continue
        name=project.path_ok(path.relative_to(root).as_posix())
        require(path.is_file() and path.stat().st_size<=big.get(name,4*1024**2)
                and len(index)<RECORD_FILES, "Evidence exceeds its separate recording budget.")
        index[name]=project.digest(path.read_bytes())
    return index
