"""List the files that belong to the source, without local files such as a virtual environment.

The audit and the source export read exactly this list. The build manifest adds files
that Git does not track yet, because the build compiles those as well.
"""
import subprocess,sys
# An unpacked source archive has no Git data to ask, so its local files are known by name.
LOCAL_DIRECTORIES={'.venv','inputs','out','dist'}

def git_files(root,*options):
    result=subprocess.run(['git','-C',str(root),'ls-files','-z',*options],stdout=subprocess.PIPE,check=True)
    # Git repeats a name for each side of an unfinished merge.
    return sorted({root/name for name in result.stdout.decode('utf-8','surrogateescape').split('\0') if name})

def is_source_tree(root):
    return (root/'tools/source_files.py').is_file()

def source_files(root):
    """Files tracked by Git in a checkout, or everything but local files in an unpacked archive."""
    if (root/'.git').exists():files=git_files(root)
    else:
        files=[]
        for f in sorted(root.rglob('*')):
            parts=f.relative_to(root).parts
            if parts[0] not in LOCAL_DIRECTORIES and not {'.git','__pycache__'}.intersection(parts):files.append(f)
    return [f for f in files if f.is_symlink() or f.is_file()]

def untracked_files(root):
    """Files that are neither tracked nor ignored, such as a new source file before git add."""
    return git_files(root,'--others','--exclude-standard') if (root/'.git').exists() else []

def warn_untracked(root):
    for f in untracked_files(root):
        print('Warning: not tracked by Git, so left out of the audit and export:',f.relative_to(root).as_posix(),file=sys.stderr)
