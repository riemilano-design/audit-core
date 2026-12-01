# -*- coding: utf-8 -*-
import json, sys
t = json.load(open(sys.argv[1], encoding="utf-8"))["file"]
print(u"、".join(sorted(x[u"名"] for x in t if x.get(u"扱い") == u"原本のまま")))
