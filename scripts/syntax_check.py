import glob
import py_compile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
paths = list(root.glob('seo_bot/*.py')) + [root / 'scripts' / 'init_db.py', root / 'airflow' / 'dags' / 'seo_pipeline.py']
for p in paths:
    print('Compiling', p)
    py_compile.compile(str(p), doraise=True)
print('Syntax check passed')
