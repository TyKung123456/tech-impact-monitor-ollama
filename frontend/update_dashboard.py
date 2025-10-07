from pathlib import Path

import sys

def replace_once(label: str, source: str, old: str, new: str) -> str:
    if old not in source:
        print(f"{label} pattern not found", file=sys.stderr)
        sys.exit(1)
    return source.replace(old, new, 1)

path = Path('app/dashboard/page.tsx')
text = path.read_text(encoding='utf-8')
had_crlf = '\r\n' in text
text = text.replace('\r\n', '\n')
text = replace_once("import block", text, "import {\n  Activity,\n  AlertTriangle,\n  ArrowUpRight,\n  CalendarRange,\n  Cpu,\n  Loader2,\n  TrendingUp,\n} from \"lucide-react\";", "import {\n  Activity,\n  AlertTriangle,\n  ArrowUpRight,\n  BarChart3,\n  CalendarRange,\n  Cpu,\n  Flame,\n  Loader2,\n  RefreshCcw,\n  Sparkles,\n  TrendingUp,\n} from \"lucide-react\";")
text = replace_once("state block", text, "  const [data, setData] = useState<DashboardResponse | null>(null);\n\n  useEffect", "  const [data, setData] = useState<DashboardResponse | null>(null);\n  const [reloadFlag, setReloadFlag] = useState<number>(0);\n\n  useEffect")
text = replace_once("effect dependency", text, "  }, [rangeDays]);", "  }, [rangeDays, reloadFlag]);")
