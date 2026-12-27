"""The real server beside a SEBI site that has just published an amended text of the ICDR Regulations.

For the browser test of the page that says what changed (frontend/tests/screens/law.spec.ts):
    python tests/amended_server.py 8499 /tmp/an-empty-folder
"""
import os
import sys
from pathlib import Path

if __name__ == "__main__":
    port, folder = int(sys.argv[1]), sys.argv[2]
    os.environ.update(EMBEDDINGS="off", LAW_WATCH="off", ADMIN_KEY="only-for-tests", LIBRARY_DIR=folder)
    here = Path(__file__).resolve().parent
    sys.path[:0] = [str(here), str(here.parent)]

    import uvicorn
    from amendment import amended, halve, lists, now_reads, site_with

    from api import app

    class Always:
        setattr = staticmethod(setattr)

    now_reads(Always, amended(halve))
    site_with(Always, lists("January 15, 2027"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
