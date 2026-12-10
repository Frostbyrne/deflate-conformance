import sys, os
sys.path.insert(0, os.path.expanduser("~/deflate-conformance/driver"))
import impls
impls.IMPLS["wuffs-62d7262"] = ["/tmp/wfix/h_snap"]
impls.IMPLS["wuffs-main"] = ["/tmp/wfix/h_main"]
import roundtrip
roundtrip.save_case = lambda *a, **k: None
roundtrip.main()
