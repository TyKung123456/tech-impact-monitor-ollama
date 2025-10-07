"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  CalendarRange,
  ChevronDown,
  ChevronUp,
  Cpu,
  Layers,
  Loader2,
  Menu,
  Search,
  TrendingUp,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { ThemeToggle } from "../../components/theme-toggle";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:6969";
const RANGE_OPTIONS = [7, 14, 30, 60];

type DailyMetric = {
  date: string;
  total_articles: number;
  high_impact_articles: number;
  avg_impact_score: number;
};

type DailyCount = {
  date: string;
  count: number;
};

type TechnologyTrend = {
  name: string;
  total_mentions: number;
  high_impact_mentions: number;
  daily_counts: DailyCount[];
};

type DashboardResponse = {
  range_start: string;
  range_end: string;
  days: number;
  high_threshold: number;
  totals: {
    articles: number;
    high_impact: number;
    average_impact: number;
  };
  daily_metrics: DailyMetric[];
  top_technologies: TechnologyTrend[];
};

type InternalSystem = {
  name: string;
  owner?: string | null;
  description?: string | null;
  category?: string | null;
  tags?: string[];
  aliases?: string[];
};

type InternalSystemsResponse = {
  total: number;
  items: InternalSystem[];
};

type ExecutiveHighlight = {
  title: string;
  value: string;
  description: string;
  icon: LucideIcon;
};

function formatDateLabel(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.valueOf())) {
    return value;
  }
  return parsed.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
}

function formatRange(start: string, end: string): string {
  const startDate = new Date(start);
  const endDate = new Date(end);
  if (Number.isNaN(startDate.valueOf()) || Number.isNaN(endDate.valueOf())) {
    return start + " - " + end;
  }
  const sameYear = startDate.getFullYear() === endDate.getFullYear();
  const options: Intl.DateTimeFormatOptions = sameYear
    ? { month: "short", day: "numeric" }
    : { year: "numeric", month: "short", day: "numeric" };
  const startLabel = startDate.toLocaleDateString(undefined, options);
  const endLabel = endDate.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
  return startLabel + " - " + endLabel;
}

function percentage(part: number, total: number): number {
  if (!total) {
    return 0;
  }
  return Math.round((part / total) * 100);
}

export default function DashboardPage() {
  const [rangeDays, setRangeDays] = useState<number>(14);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [systems, setSystems] = useState<InternalSystem[]>([]);
  const [systemsLoading, setSystemsLoading] = useState<boolean>(false);
  const [systemsError, setSystemsError] = useState<string | null>(null);
  const [softwareQuery, setSoftwareQuery] = useState<string>("");
  const [softwareCollapsed, setSoftwareCollapsed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const fetchData = async () => {
      setLoading(true);
      setError(null);
      try {
        const url = API_BASE + "/api/v2/dashboard/trends?days=" + rangeDays;
        const res = await fetch(url, { signal: controller.signal });
        if (!res.ok) {
          throw new Error("HTTP " + res.status);
        }
        const payload: DashboardResponse = await res.json();
        setData(payload);
      } catch (err) {
        if ((err as Error).name === "AbortError") {
          return;
        }
        setError((err as Error).message ?? "Failed to load dashboard data");
      } finally {
        setLoading(false);
      }
    };

    fetchData();
    return () => controller.abort();
  }, [rangeDays]);

  useEffect(() => {
    const controller = new AbortController();
    const fetchSystems = async () => {
      setSystemsLoading(true);
      setSystemsError(null);
      try {
        const url = API_BASE + "/api/v2/internal-systems?limit=1000";
        const res = await fetch(url, { signal: controller.signal });
        if (!res.ok) {
          throw new Error("HTTP " + res.status);
        }
        const payload: InternalSystemsResponse = await res.json();
        setSystems(payload.items ?? []);
      } catch (err) {
        if ((err as Error).name === "AbortError") {
          return;
        }
        setSystemsError((err as Error).message ?? "ไม่สามารถดึงข้อมูลรายชื่อซอฟต์แวร์ได้");
      } finally {
        setSystemsLoading(false);
      }
    };

    fetchSystems();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!menuOpen) {
      return;
    }
    const handleClick = (event: MouseEvent) => {
      if (!menuRef.current) {
        return;
      }
      if (!menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClick);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleClick);
      document.removeEventListener("keydown", handleKey);
    };
  }, [menuOpen]);

  const dailyMetrics = data?.daily_metrics ?? [];
  const topTechnologies = data?.top_technologies ?? [];

  const latestDay = useMemo(() => {
    if (!dailyMetrics.length) {
      return null;
    }
    return dailyMetrics[dailyMetrics.length - 1];
  }, [dailyMetrics]);

  const maxDailyTotal = useMemo(() => {
    if (!dailyMetrics.length) {
      return 1;
    }
    return Math.max(...dailyMetrics.map((metric) => metric.total_articles), 1);
  }, [dailyMetrics]);

  const topMentions = useMemo(() => {
    if (!topTechnologies.length) {
      return 1;
    }
    return Math.max(...topTechnologies.map((tech) => tech.total_mentions), 1);
  }, [topTechnologies]);

  const executiveHighlights = useMemo<ExecutiveHighlight[]>(() => {
    if (!data) {
      return [];
    }

    const totalArticles = data.totals.articles;
    const totalHighImpact = data.totals.high_impact;
    const highImpactRatio = percentage(totalHighImpact, totalArticles);
    const dailyAverage = data.days ? Math.round(totalArticles / data.days) : 0;
    const topTechnology = topTechnologies[0];
    const latestTotal = latestDay?.total_articles ?? null;
    const avgHighPerDay =
      data.days && data.days > 0 ? totalHighImpact / data.days : 0;

    return [
      {
        title: "ข่าววันนี้เทียบค่าเฉลี่ย",
        value: latestTotal !== null ? `${latestTotal} ข่าว` : "ยังไม่มีข้อมูล",
        description:
          latestTotal !== null && dailyAverage
            ? (() => {
                const diff = latestTotal - dailyAverage;
                if (diff === 0) {
                  return `เท่ากับค่าเฉลี่ย ${dailyAverage} ข่าวต่อวัน`;
                }
                const diffLabel = Math.abs(diff);
                return `${diff > 0 ? "สูงกว่า" : "ต่ำกว่า"}ค่าเฉลี่ย ${diffLabel} ข่าว (เฉลี่ย ${dailyAverage} ข่าวต่อวัน)`;
              })()
            : "รอข้อมูลข่าวประจำวันเพิ่มเติม",
        icon: AlertTriangle,
      },
      {
        title: "High Impact ต่อวัน",
        value: Number.isFinite(avgHighPerDay)
          ? `${avgHighPerDay.toFixed(1)} ข่าว`
          : "–",
        description: totalArticles
          ? `คิดเป็น ${highImpactRatio}% ของข่าวทั้งหมดในช่วง ${data.days} วัน`
          : "กำลังประมวลผลข้อมูล High Impact",
        icon: TrendingUp,
      },
      {
        title: "เทคโนโลยีที่ถูกกล่าวถึงมากที่สุด",
        value: topTechnology ? topTechnology.name : "ยังไม่พบข้อมูล",
        description: topTechnology
          ? `ถูกกล่าวถึง ${topTechnology.total_mentions} ครั้ง (${percentage(
              topTechnology.high_impact_mentions,
              topTechnology.total_mentions,
            )}% High Impact)`
          : "รอข้อมูลการอ้างอิงเทคโนโลยีเพิ่มเติม",
        icon: Activity,
      },
    ];
  }, [data, topTechnologies, latestDay]);

  const filteredSystems = useMemo(() => {
    const query = softwareQuery.trim().toLowerCase();
    if (!query) {
      return systems;
    }
    return systems.filter((item) => {
      const parts: string[] = [
        item.name,
        item.category ?? "",
        item.owner ?? "",
        item.description ?? "",
        ...(item.aliases ?? []),
        ...(item.tags ?? []),
      ]
        .filter((part): part is string => Boolean(part))
        .map((part) => part.toLowerCase());
      return parts.some((part) => part.includes(query));
    });
  }, [systems, softwareQuery]);

  const categoryOverview = useMemo(() => {
    const counters = new Map<string, number>();
    systems.forEach((item) => {
      const label = item.category && item.category.trim() ? item.category.trim() : "ไม่ระบุหมวดหมู่";
      counters.set(label, (counters.get(label) ?? 0) + 1);
    });
    return Array.from(counters.entries())
      .map(([label, count]) => ({ label, count }))
      .sort((a, b) => b.count - a.count)
      .slice(0, 5);
  }, [systems]);

  return (
    <div className="min-h-screen bg-zinc-50 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-200">
      <header className="sticky top-0 z-40 border-b border-zinc-200/70 bg-white/80 backdrop-blur dark:border-zinc-800/60 dark:bg-zinc-950/80">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4">
          <div className="flex items-center gap-3">
            <div className="relative" ref={menuRef}>
              <button
                type="button"
                className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-zinc-200 bg-white text-zinc-700 transition hover:bg-zinc-100 focus:outline-none focus:ring-2 focus:ring-blue-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
                onClick={() => setMenuOpen((prev) => !prev)}
                aria-label="เปิดเมนูนำทาง"
                aria-expanded={menuOpen}
              >
                <Menu className="h-5 w-5" />
              </button>
              {menuOpen && (
                <div className="absolute left-0 top-full z-50 mt-2 w-56 rounded-xl border border-zinc-200 bg-white p-2 shadow-lg dark:border-zinc-800 dark:bg-zinc-900">
                  <Link
                    href="/"
                    className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-zinc-700 hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-zinc-800"
                    onClick={() => setMenuOpen(false)}
                  >
                    <ArrowUpRight className="h-4 w-4" />
                    <span>กลับสู่ Tech Impact</span>
                  </Link>
                </div>
              )}
            </div>
            <div className="flex flex-col">
              <span className="text-xs uppercase tracking-wide text-zinc-500 dark:text-zinc-400">Dashboard</span>
              <h1 className="text-lg font-bold">Tech Impact Trends</h1>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-white px-3 py-1 text-xs text-zinc-600 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
              <CalendarRange className="h-4 w-4" />
              {data ? formatRange(data.range_start, data.range_end) : "Loading..."}
            </div>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-7xl flex-col gap-8 px-4 py-6">
        <section className="flex flex-col gap-4 rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">ภาพรวมช่วง {rangeDays} วันล่าสุด</h2>
              <p className="text-sm text-zinc-500 dark:text-zinc-400">
                วิเคราะห์แนวโน้มข่าวและเทคโนโลยีที่ถูกอ้างอิงภายในองค์กร
              </p>
            </div>
            <div className="flex items-center gap-2 rounded-full border border-zinc-200 bg-zinc-100 p-1 text-xs dark:border-zinc-800 dark:bg-zinc-800/60">
              {RANGE_OPTIONS.map((days) => {
                const isSelected = days === rangeDays;
                const buttonClass =
                  "rounded-full px-3 py-1 font-medium transition " +
                  (isSelected
                    ? "bg-blue-600 text-white shadow"
                    : "text-zinc-600 hover:bg-white dark:text-zinc-300 dark:hover:bg-zinc-900");
                return (
                  <button
                    key={days}
                    type="button"
                    className={buttonClass}
                    onClick={() => setRangeDays(days)}
                    disabled={loading && isSelected}
                  >
                    {days} วัน
                  </button>
                );
              })}
            </div>
          </div>

          {loading && (
            <div className="flex items-center gap-2 text-sm text-zinc-500 dark:text-zinc-400">
              <Loader2 className="h-4 w-4 animate-spin" /> กำลังโหลดข้อมูล...
            </div>
          )}

          {error && !loading && (
            <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900/50 dark:bg-red-900/30 dark:text-red-200">
              <AlertTriangle className="h-4 w-4" />
              {error}
            </div>
          )}

          {data && !loading && !error && (
            <div className="flex flex-col gap-5">
              <div className="grid gap-4 md:grid-cols-3">
                <div className="rounded-xl border border-zinc-200 bg-zinc-100 p-4 dark:border-zinc-800 dark:bg-zinc-900/60">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">ข่าวทั้งหมด</span>
                    <Activity className="h-4 w-4 text-blue-500" />
                  </div>
                  <div className="mt-2 text-3xl font-bold">{data.totals.articles}</div>
                  <p className="text-xs text-zinc-500 dark:text-zinc-400">เฉลี่ย {Math.round(data.totals.articles / data.days)} ข่าวต่อวัน</p>
                </div>

                <div className="rounded-xl border border-zinc-200 bg-zinc-100 p-4 dark:border-zinc-800 dark:bg-zinc-900/60">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">High Impact</span>
                    <TrendingUp className="h-4 w-4 text-rose-500" />
                  </div>
                  <div className="mt-2 text-3xl font-bold">{data.totals.high_impact}</div>
                  <p className="text-xs text-zinc-500 dark:text-zinc-400">
                    {percentage(data.totals.high_impact, data.totals.articles)}% ของข่าวทั้งหมด
                  </p>
                </div>

                <div className="rounded-xl border border-zinc-200 bg-zinc-100 p-4 dark:border-zinc-800 dark:bg-zinc-900/60">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">คะแนนเฉลี่ย</span>
                    <Cpu className="h-4 w-4 text-emerald-500" />
                  </div>
                  <div className="mt-2 text-3xl font-bold">{data.totals.average_impact.toFixed(1)}</div>
                  <p className="text-xs text-zinc-500 dark:text-zinc-400">
                    Threshold High Impact ≥ {data.high_threshold}
                  </p>
                </div>
              </div>

              <div className="flex flex-col gap-4">
                <div>
                  <h3 className="text-sm font-semibold text-zinc-600 dark:text-zinc-300">ผลการวิเคราะห์</h3>
                  <p className="text-xs text-zinc-500 dark:text-zinc-400">ภาพรวมข้อมูลสำคัญเพื่อการตัดสินใจอย่างรวดเร็ว</p>
                </div>
                <div className="grid gap-4 md:grid-cols-3">
                  {executiveHighlights.map((item) => {
                    const Icon = item.icon;
                    return (
                      <div
                        key={item.title}
                        className="flex h-full flex-col gap-3 rounded-xl border border-zinc-200 bg-zinc-100 p-4 dark:border-zinc-800 dark:bg-zinc-900/60"
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">{item.title}</span>
                          <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-blue-500/10 text-blue-600 dark:bg-blue-500/20 dark:text-blue-200">
                            <Icon className="h-4 w-4" />
                          </span>
                        </div>
                        <div className="text-3xl font-bold">{item.value}</div>
                        <p className="text-xs text-zinc-500 dark:text-zinc-400">{item.description}</p>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}
        </section>

        <section className="grid gap-6 lg:grid-cols-2">
          <div className="flex h-full flex-col gap-4 rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-base font-semibold">Daily News Trend</h3>
                <p className="text-sm text-zinc-500 dark:text-zinc-400">จำนวนข่าวต่อวัน และสัดส่วน High Impact</p>
              </div>
              {latestDay && (
                <div className="rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs text-blue-700 dark:border-blue-900/50 dark:bg-blue-900/30 dark:text-blue-200">
                  วันนี้ {latestDay.total_articles} ข่าว
                </div>
              )}
            </div>

            {(!dailyMetrics.length || !data) && !loading ? (
              <div className="flex flex-1 items-center justify-center rounded-xl border border-dashed border-zinc-300 text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
                ไม่มีข้อมูลในช่วงเวลานี้
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                {dailyMetrics.map((metric) => {
                  const rawWidth = Math.max((metric.total_articles / maxDailyTotal) * 100, 4);
                  const widthStyle = { width: rawWidth + "%" };
                  const highImpactTitle = metric.high_impact_articles + " high impact";
                  return (
                    <div key={metric.date} className="flex items-center gap-3 text-xs">
                      <span className="w-20 shrink-0 text-right font-medium text-zinc-500 dark:text-zinc-400">
                        {formatDateLabel(metric.date)}
                      </span>
                      <div className="relative h-3 flex-1 rounded-full bg-zinc-200 dark:bg-zinc-800">
                        <div className="h-3 rounded-full bg-gradient-to-r from-blue-500 via-indigo-500 to-purple-500" style={widthStyle} />
                        {metric.high_impact_articles > 0 && (
                          <div className="absolute inset-y-0 right-0 flex items-center justify-end pr-2 text-[10px] font-semibold text-white" title={highImpactTitle}>
                            +{metric.high_impact_articles}
                          </div>
                        )}
                      </div>
                      <span className="w-10 text-right font-semibold text-zinc-700 dark:text-zinc-200">
                        {metric.total_articles}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="flex h-full flex-col gap-4 rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-base font-semibold">Internal Software Mentions</h3>
                <p className="text-sm text-zinc-500 dark:text-zinc-400">
                  เทคโนโลยีภายในที่ถูกกล่าวถึงมากที่สุดพร้อมแนวโน้มรายวัน
                </p>
              </div>
            </div>

            {!topTechnologies.length ? (
              <div className="flex flex-1 items-center justify-center rounded-xl border border-dashed border-zinc-300 text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
                ยังไม่พบการอ้างอิงเทคโนโลยีภายในในช่วงเวลานี้
              </div>
            ) : (
              <div className="flex flex-col gap-4">
                {topTechnologies.map((tech) => (
                  <div key={tech.name} className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <div className="text-sm font-semibold">{tech.name}</div>
                        <div className="text-xs text-zinc-500 dark:text-zinc-400">
                          High impact {tech.high_impact_mentions} ({percentage(tech.high_impact_mentions, tech.total_mentions)}%)
                        </div>
                      </div>
                      <div className="text-right text-sm font-semibold text-blue-600 dark:text-blue-300">
                        {tech.total_mentions} mentions
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      {tech.daily_counts.length === 0 ? (
                        <span className="text-xs text-zinc-500 dark:text-zinc-400">ไม่มีข้อมูลรายวัน</span>
                      ) : (
                        tech.daily_counts.map((item) => {
                          const rawIntensity = Math.max((item.count / topMentions) * 100, 8);
                          const intensityStyle = { width: rawIntensity + "%" };
                          return (
                            <div
                              key={tech.name + "-" + item.date}
                              className="flex items-center gap-2 rounded-full border border-zinc-200 bg-zinc-100 px-3 py-1 text-xs text-zinc-700 dark:border-zinc-800 dark:bg-zinc-800/70 dark:text-zinc-200"
                            >
                              <span className="font-medium">{formatDateLabel(item.date)}</span>
                              <span className="inline-flex h-2 w-12 rounded-full bg-blue-500/40" style={intensityStyle} />
                              <span className="font-semibold">{item.count}</span>
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        <section className="flex flex-col gap-5 rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-2">
              <Layers className="mt-0.5 h-5 w-5 text-blue-500 dark:text-blue-300" />
              <div>
                <h2 className="text-base font-semibold">รายการซอฟต์แวร์ภายในทั้งหมด</h2>
                <p className="text-sm text-zinc-500 dark:text-zinc-400">
                  ตรวจสอบระบบและแพลตฟอร์มทั้งหมดที่ใช้ภายในองค์กรเพื่อช่วยประเมินผลกระทบ
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <div className="inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-zinc-100 px-3 py-1 text-xs font-medium text-zinc-600 dark:border-zinc-800 dark:bg-zinc-800/70 dark:text-zinc-300">
                ทั้งหมด {systems.length} รายการ
              </div>
              <button
                type="button"
                className="inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-white px-3 py-1 text-xs font-semibold text-zinc-600 transition hover:bg-zinc-100 focus:outline-none focus:ring-2 focus:ring-blue-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800 dark:focus:ring-blue-400"
                onClick={() => setSoftwareCollapsed((prev) => !prev)}
                aria-pressed={softwareCollapsed}
                aria-label={softwareCollapsed ? "แสดงรายการซอฟต์แวร์ภายใน" : "ย่อรายการซอฟต์แวร์ภายใน"}
              >
                {softwareCollapsed ? (
                  <>
                    <ChevronDown className="h-4 w-4" />
                    <span>แสดงรายการ</span>
                  </>
                ) : (
                  <>
                    <ChevronUp className="h-4 w-4" />
                    <span>ย่อรายการ</span>
                  </>
                )}
              </button>
            </div>
          </div>

          {softwareCollapsed ? (
            <div className="flex items-center justify-center rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
              รายการซอฟต์แวร์ถูกย่อไว้ คลิก “แสดงรายการ” เพื่อดูรายละเอียด
            </div>
          ) : (
            <>
              <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                <div className="relative w-full md:max-w-sm">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
                  <input
                    value={softwareQuery}
                    onChange={(event) => setSoftwareQuery(event.target.value)}
                    placeholder="ค้นหาชื่อ หมวดหมู่ หรือแท็ก"
                    className="w-full rounded-full border border-zinc-200 bg-zinc-50 py-2 pl-9 pr-3 text-sm outline-none transition focus:border-blue-500 focus:bg-white dark:border-zinc-800 dark:bg-zinc-900 dark:focus:border-blue-400"
                  />
                </div>
                {categoryOverview.length > 0 && (
                  <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-500 dark:text-zinc-400">
                    หมวดหมู่ยอดนิยม:
                    {categoryOverview.map((item) => (
                      <span
                        key={item.label}
                        className="inline-flex items-center gap-2 rounded-full border border-zinc-200 bg-zinc-100 px-3 py-1 font-medium dark:border-zinc-800 dark:bg-zinc-800/70"
                      >
                        {item.label}
                        <span className="text-blue-600 dark:text-blue-200">{item.count}</span>
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {systemsError && (
                <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900/40 dark:bg-red-900/30 dark:text-red-200">
                  <AlertTriangle className="h-4 w-4" />
                  {systemsError}
                </div>
              )}

              {systemsLoading ? (
                <div className="flex items-center gap-2 text-sm text-zinc-500 dark:text-zinc-400">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  กำลังดึงรายชื่อซอฟต์แวร์...
                </div>
              ) : filteredSystems.length === 0 ? (
                <div className="flex items-center justify-center rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
                  ไม่พบซอฟต์แวร์ที่ตรงกับเงื่อนไขที่ค้นหา
                </div>
              ) : (
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                  {filteredSystems.map((system) => {
                    const hasOwner =
                      typeof system.owner === "string" &&
                      system.owner.trim().length > 0 &&
                      system.owner.trim().toLowerCase() !== "unassigned";
                    const displayTags = (system.tags ?? []).filter((tag) => tag.trim().length > 0).slice(0, 4);
                    const displayAliases = (system.aliases ?? []).filter((alias) => alias.trim().length > 0).slice(0, 3);
                    return (
                      <div
                        key={system.name}
                        className="flex h-full flex-col gap-3 rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900/70"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <div className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{system.name}</div>
                            {system.category && (
                              <div className="text-xs text-zinc-500 dark:text-zinc-400">{system.category}</div>
                            )}
                          </div>
                          {hasOwner && (
                            <span className="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-[11px] font-medium text-blue-600 dark:border-blue-900/40 dark:bg-blue-900/30 dark:text-blue-200">
                              {system.owner}
                            </span>
                          )}
                        </div>

                        {system.description && system.description.trim().length > 0 && (
                          <p className="text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">{system.description}</p>
                        )}

                        {displayAliases.length > 0 && (
                          <div className="flex flex-wrap gap-1 text-[11px] text-zinc-500 dark:text-zinc-400">
                            <span className="font-semibold text-zinc-600 dark:text-zinc-300">AKA:</span>
                            {displayAliases.map((alias) => (
                              <span key={system.name + "-alias-" + alias} className="rounded-full bg-zinc-100 px-2 py-0.5 dark:bg-zinc-800/70">
                                {alias}
                              </span>
                            ))}
                          </div>
                        )}

                        {displayTags.length > 0 && (
                          <div className="mt-auto flex flex-wrap gap-2">
                            {displayTags.map((tag) => (
                              <span
                                key={system.name + "-tag-" + tag}
                                className="inline-flex items-center rounded-full border border-zinc-200 bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-600 dark:border-zinc-700 dark:bg-zinc-800/70 dark:text-zinc-300"
                              >
                                #{tag}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </>
          )}
        </section>
      </main>
    </div>
  );
}
