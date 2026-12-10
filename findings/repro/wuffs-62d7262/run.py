import sys, os
import multiprocessing as _m; _m.set_start_method("fork", force=True)
sys.path.insert(0, os.path.expanduser("~/deflate-conformance/driver"))
import impls
impls.IMPLS["wuffs-62d7262"] = ["/tmp/wfix/h_snap"]
impls.IMPLS["wuffs-main"] = ["/tmp/wfix/h_main"]
import decoderdiff
decoderdiff.OUT = "/tmp/wfix/out"
decoderdiff.main()
