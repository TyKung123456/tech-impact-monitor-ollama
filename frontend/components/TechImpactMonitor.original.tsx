
"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import Link from "next/link";
import { Bell, Clock, Link2, Loader2, Newspaper, Search, Shield, Sparkles, Tag } from "lucide-react";
import { ThemeToggle } from "./theme-toggle";
import { useTheme } from "next-themes";

type Article = {
  id: number;
  url: string;
  title: string;
  source?: string;
  topic: string;
  reason: string;
  technologies: string[];
  published_at?: string;
  impact_score: number;
};

type SearchResponse = {
  total: number;
  items: Article[];
};

type MatchedTechDetail = {
  name: string;
  matched_on?: string;
  matched_value?: string;
  owner?: string | null;
  aliases?: string[];
  description?: string | null;
  category?: string | null;
  tags?: string[];
  confidence?: number | null;
};

type ReanalyzeResponse = {
  selected: number;
  processed: number;
  matched: number;
  updated: number;
  skipped: number;
  errors: string[];
  prompt?: string | null;
};

type UrlAnalysisResponse = {
  url: string;
  status: "success" | "failed";
  title?: string;
  reason?: string;
  analysis?: {
    topic: string;
    impact_score: number;
    classification_score?: number;
    summary?: string;
    actions?: string[];
    severity?: number;
    confidence?: number;
    matched_technologies?: string[];
    matched_details?: MatchedTechDetail[];
    risk_level?: string;
    raw_classify_meta?: Record<string, unknown> | null;
    raw_impact_meta?: Record<string, unknown> | null;
  };
};

type SortOption = "impact_desc" | "impact_asc" | "published_desc" | "published_asc";

type ImpactBadgeProps = {
  score?: number | null;
  size?: "sm" | "md";
  prefix?: string;
};

function ImpactBadge({ score, size = "md", prefix = "Impact" }: ImpactBadgeProps) {
  if (typeof score !== "number" || Number.isNaN(score)) {
    return null;
  }

  const level = score >= 80 ? "high" : score >= 50 ? "medium" : "low";
  const palette: Record<"high" | "medium" | "low", string> = {
    high: "border-red-500/70 text-red-600 dark:text-red-300 bg-red-500/10",
    medium: "border-yellow-400/70 text-yellow-600 dark:text-yellow-300 bg-yellow-500/10",
    low: "border-green-500/70 text-green-600 dark:text-green-300 bg-green-500/10",
  };
  const sizing = size === "sm" ? "text-xs px-2 py-0.5" : "text-sm px-3 py-1";
  const label = `${prefix} ${Math.round(score)}`;

  return (
    <span className={`inline-flex items-center justify-center rounded-full border font-semibold ${sizing} ${palette[level]}`}>
      {label}
    </span>
  );
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:6969";
const DEFAULT_PROMPT = "Analyze these visible technology news items and summarize key impacts, urgency, and recommended actions for IT leadership.";

const sortOptions: Array<{ value: SortOption; label: string }> = [
  { value: "impact_desc", label: "Impact — High to Low" },
  { value: "impact_asc", label: "Impact — Low to High" },
  { value: "published_desc", label: "Published — Newest" },
  { value: "published_asc", label: "Published — Oldest" },
];

export default function TechImpactMonitor() {
  const [query, setQuery] = useState("");
  const [tech, setTech] = useState<string | null>(null);
  const [articles, setArticles] = useState<Article[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedArticle, setSelectedArticle] = useState<Article | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [highImpactNotifications, setHighImpactNotifications] = useState<Article[]>([]);
  const [totalHighImpactCount, setTotalHighImpactCount] = useState(0);
  const [showNotifications, setShowNotifications] = useState(false);
  const notificationRef = useRef<HTMLDivElement>(null);

  const [urlToAnalyze, setUrlToAnalyze] = useState("");
  const [singleAnalyzing, setSingleAnalyzing] = useState(false);
  const [singleAnalysisMessage, setSingleAnalysisMessage] = useState<string | null>(null);
  const [singleAnalysisResult, setSingleAnalysisResult] = useState<UrlAnalysisResponse | null>(null);

  const [sortOption, setSortOption] = useState<SortOption>("impact_desc");

  const currentAnalysis = singleAnalysisResult?.analysis;

  const fetchArticles = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (query.trim()) params.set("query", query.trim());
    if (tech) params.set("technology", tech);
    params.set("sort", sortOption);
    params.set("limit", "24");

    try {
      const res = await fetch(`${API_BASE}/articles?${params.toString()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      const data: SearchResponse = await res.json();
      setArticles(data.items);
      setSelectedArticle((previous) => {
        if (previous && data.items.some((item) => item.id === previous.id)) {
          return previous;
        }
        return data.items[0] ?? null;
      });

      const impactList = data.items.filter((article) => article.impact_score > 80);
      setHighImpactNotifications(impactList);
      setTotalHighImpactCount(impactList.length);
      setNotice(null);
    } catch (error) {
      console.error("Failed to fetch articles:", error);
      setArticles([]);
      setSelectedArticle(null);
      setHighImpactNotifications([]);
      setTotalHighImpactCount(0);
      setNotice("Unable to load articles. Try adjusting your filters.");
    } finally {
      setLoading(false);
    }
  }, [query, sortOption, tech]);

  useEffect(() => {
    fetchArticles();
  }, [fetchArticles]);

  useEffect(() => {
    const handler = (event: MouseEvent) => {
      if (notificationRef.current && !notificationRef.current.contains(event.target as Node)) {
        setShowNotifications(false);
      }
    };

    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  useEffect(() => {
    if (!selectedArticle) return;
    if (!articles.some((article) => article.id === selectedArticle.id)) {
      setSelectedArticle(null);
    }
  }, [articles, selectedArticle]);

  const technologies = useMemo(() => {
    const values = new Set<string>();
    articles.forEach((article) => {
      article.technologies.forEach((name) => values.add(name));
    });
    return Array.from(values).sort((a, b) => a.localeCompare(b));
  }, [articles]);

  const handleAnalyzeUrl = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const trimmedUrl = urlToAnalyze.trim();
    if (!trimmedUrl) {
      setSingleAnalysisResult(null);
      setSingleAnalysisMessage("Please enter a URL to analyze.");
      return;
    }

    setSingleAnalysisMessage(null);
    setSingleAnalysisResult(null);
    setSingleAnalyzing(true);
    try {
      const res = await fetch(`${API_BASE}/api/v2/articles/analyze_url`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: trimmedUrl }),
      });

      if (!res.ok) {
        const errorText = await res.text();
        throw new Error(errorText || `HTTP ${res.status}`);
      }

      const data: UrlAnalysisResponse = await res.json();
      if (data.status === "success") {
        setSingleAnalysisResult(data);
        const impactText = typeof data.analysis?.impact_score === "number" ? data.analysis.impact_score.toFixed(0) : "N/A";
        setSingleAnalysisMessage(`Analysis successful for: ${data.title || trimmedUrl}. Impact: ${impactText}`);
        setUrlToAnalyze("");
        await fetchArticles();
      } else {
        setSingleAnalysisMessage(`Analysis failed: ${data.reason || "Unknown error"}`);
      }
    } catch (error) {
      console.error("Failed to analyze URL:", error);
      setSingleAnalysisMessage("Failed to analyze URL. Please try again.");
    } finally {
      setSingleAnalyzing(false);
    }
  };

  const formatDate = (value?: string) => (value ? new Date(value).toLocaleString() : "");

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b border-zinc-200/60 bg-white/70 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/70">
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3">
          <Link href="/" passHref legacyBehavior>
            <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
              <button
                type="button"
                className="flex items-center gap-2"
                onClick={() => {
                  setQuery("");
                  setTech(null);
                }}
              >
                <Shield className="h-6 w-6" />
                <span className="text-lg font-bold">Tech Impact Monitor</span>
              </button>
            </motion.div>
          </Link>

          <div className="flex-1" />

          <div className="relative w-full max-w-xl">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 opacity-70" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search news (e.g. Windows 10, OpenCV, GitLab)"
              className="w-full rounded-2xl border border-zinc-200 bg-zinc-100 px-10 py-2 outline-none transition focus:border-blue-500 focus:bg-white dark:border-zinc-800 dark:bg-zinc-900"
            />
          </div>

          <div className="ml-3 flex items-center gap-2">
            <div className="relative" ref={notificationRef}>
              <button
                type="button"
                className="relative rounded-xl border border-zinc-200 p-2 dark:border-zinc-800"
                onClick={() => setShowNotifications((previous) => !previous)}
              >
                <Bell className="h-5 w-5" />
                {totalHighImpactCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-red-500 text-xs text-white">
                    {totalHighImpactCount}
                  </span>
                )}
              </button>

              {showNotifications && highImpactNotifications.length > 0 && (
                <div className="absolute right-0 mt-2 w-80 rounded-lg border border-zinc-200 bg-white shadow-lg dark:border-zinc-800 dark:bg-zinc-900">
                  <div className="border-b border-zinc-200 p-3 font-semibold dark:border-zinc-800">High Impact News</div>
                  <ul className="max-h-60 overflow-y-auto">
                    {highImpactNotifications.map((article) => (
                      <li key={article.id} className="border-b border-zinc-100 last:border-b-0 dark:border-zinc-800">
                        <button
                          type="button"
                          className="block w-full p-3 text-left hover:bg-zinc-50 dark:hover:bg-zinc-800"
                          onClick={() => {
                            setQuery(article.title);
                            setTech(null);
                            setSelectedArticle(article);
                            setShowNotifications(false);
                          }}
                        >
                          <div className="line-clamp-2 text-sm font-medium">{article.title}</div>
                          <div className="mt-1">
                            <ImpactBadge score={article.impact_score} size="sm" />
                          </div>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl grid-cols-12 gap-6 px-4 py-6">
        <div className="col-span-12 lg:col-span-8">
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className={`rounded-2xl border px-3 py-1 text-xs transition-colors ${
                  tech === null
                    ? "border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-900"
                    : "border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
                }`}
                onClick={() => setTech(null)}
              >
                All
              </button>
              {technologies.map((name) => (
                <button
                  key={name}
                  type="button"
                  className={`rounded-2xl border px-3 py-1 text-xs transition-colors ${
                    tech === name
                      ? "border-blue-500 bg-blue-500 text-white"
                      : "border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
                  }`}
                  onClick={() => setTech(name)}
                >
                  {name}
                </button>
              ))}
            </div>

            <label className="flex items-center gap-2 rounded-2xl border border-zinc-200 bg-white px-3 py-2 text-xs font-medium text-zinc-600 shadow-sm dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300">
              <span className="uppercase tracking-wide">Sort by</span>
              <select
                value={sortOption}
                onChange={(event) => setSortOption(event.target.value as SortOption)}
                className="rounded-xl border border-zinc-200 bg-white px-3 py-2 text-xs font-medium outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-200 dark:border-zinc-700 dark:bg-zinc-900"
              >
                {sortOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {notice && (
            <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700 dark:border-amber-900/40 dark:bg-amber-900/20 dark:text-amber-200">
              {notice}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {loading && <div className="col-span-full text-sm opacity-60">Loading articles...</div>}
            {!loading && articles.length === 0 && (
              <div className="col-span-full text-sm opacity-60">No articles found.</div>
            )}
            {articles.map((article) => {
              const isSelected = selectedArticle?.id === article.id;
              return (
                <motion.div key={article.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                  <a
                    href={article.url}
                    target="_blank"
                    rel="noreferrer"
                    className={`block rounded-2xl border bg-white p-4 transition-shadow dark:bg-zinc-950 ${
                      isSelected ? "border-blue-500 shadow-lg" : "border-zinc-200 hover:shadow-md dark:border-zinc-800"
                    }`}
                    onMouseEnter={() => setSelectedArticle(article)}
                    onFocus={() => setSelectedArticle(article)}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <span className="flex items-center gap-1 text-xs opacity-70">
                        <Newspaper className="h-3.5 w-3.5" />
                        {article.source || "unknown"}
                      </span>
                      <ImpactBadge score={article.impact_score} size="sm" />
                    </div>
                    <h3 className="mt-2 font-semibold leading-snug">{article.title}</h3>
                    <p className="mt-2 line-clamp-2 text-sm opacity-80">{article.reason || "No AI summary yet."}</p>
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      {article.technologies.map((techName) => (
                        <span
                          key={`${article.id}-${techName}`}
                          className="inline-flex items-center gap-1 rounded-full border border-zinc-200 px-2 py-0.5 text-xs dark:border-zinc-800"
                        >
                          <Tag className="h-3 w-3" />
                          {techName}
                        </span>
                      ))}
                    </div>
                  </a>
                </motion.div>
              );
            })}
          </div>
        </div>

        <div className="col-span-12 space-y-4 lg:col-span-4">
          <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-zinc-950">
            <div className="flex items-center gap-2">
              <Link2 className="h-4 w-4" />
              <div>
                <div className="font-semibold">Analyze Single URL</div>
                <div className="text-xs opacity-70">Gemini-powered impact summary</div>
              </div>
            </div>

            <p className="mt-3 text-xs opacity-70">Paste a news link to generate a real-time analysis.</p>

            <form onSubmit={handleAnalyzeUrl} className="mt-4 space-y-3">
              <input
                type="url"
                value={urlToAnalyze}
                onChange={(event) => setUrlToAnalyze(event.target.value)}
                placeholder="https://example.com/news"
                className="w-full rounded-xl border border-zinc-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-200 dark:border-zinc-800 dark:bg-zinc-950"
                required
              />
              <button
                type="submit"
                disabled={singleAnalyzing}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-3 py-2 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {singleAnalyzing ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Analyzing...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    <span>Analyze link</span>
                  </>
                )}
              </button>
            </form>

            {singleAnalysisMessage && (
              <div
                className={`mt-3 text-sm ${
                  singleAnalysisResult?.status === "success"
                    ? "text-green-600 dark:text-green-400"
                    : "text-red-600 dark:text-red-400"
                }`}
              >
                {singleAnalysisMessage}
              </div>
            )}

            {singleAnalysisResult?.status === "success" && currentAnalysis && (
              <div className="mt-4 space-y-3 text-sm">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{currentAnalysis.topic}</span>
                  {typeof currentAnalysis?.impact_score === "number" && (
                    <ImpactBadge score={currentAnalysis.impact_score} size="md" />
                  )}
                </div>
                {currentAnalysis.summary && <p className="leading-relaxed">{currentAnalysis.summary}</p>}
                {currentAnalysis.actions && currentAnalysis.actions.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold uppercase opacity-70">Recommended actions</div>
                    <ul className="mt-1 space-y-1">
                      {currentAnalysis.actions.map((action, index) => (
                        <li key={index} className="flex items-start gap-2">
                          <span className="mt-1 h-1.5 w-1.5 rounded-full bg-blue-500" />
                          <span>{action}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {currentAnalysis.matched_technologies && currentAnalysis.matched_technologies.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold uppercase opacity-70">Matched technologies</div>
                    <div className="mt-1 flex flex-wrap gap-2">
                      {currentAnalysis.matched_technologies.map((techName) => (
                        <span
                          key={techName}
                          className="inline-flex items-center gap-1 rounded-full border border-blue-200/70 bg-blue-50 px-2 py-0.5 text-xs text-blue-700"
                        >
                          <Tag className="h-3 w-3" />
                          {techName}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-zinc-950">
            <div className="flex items-center gap-2">
              <BrainIcon />
              <div>
                <div className="font-semibold">Article Details</div>
                <div className="text-xs opacity-70">Insights from existing AI analysis</div>
              </div>
            </div>

            <div className="mt-4 space-y-4">
              {selectedArticle ? (
                <>
                  <div>
                    <div className="text-sm font-semibold leading-snug">{selectedArticle.title}</div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs opacity-70">
                      <span className="inline-flex items-center gap-1">
                        <Newspaper className="h-3.5 w-3.5" />
                        {selectedArticle.source || "unknown"}
                      </span>
                      {selectedArticle.published_at && (
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5" />
                          {formatDate(selectedArticle.published_at)}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-sm">
                    <span className="inline-flex items-center gap-1 text-xs uppercase tracking-wide">
                      <Shield className="h-3.5 w-3.5" />
                      {selectedArticle.topic}
                    </span>
                    <ImpactBadge score={selectedArticle.impact_score} size="md" />
                  </div>

                  {selectedArticle.reason ? (
                    <p className="text-sm leading-relaxed">{selectedArticle.reason}</p>
                  ) : (
                    <p className="text-sm.opacity-70">No AI summary stored for this article yet.</p>
                  )}

                  <div>
                    <div className="text-xs font-semibold uppercase.opacity-70">Technologies</div>
                    {selectedArticle.technologies.length ? (
                      <div className="mt-2 flex.flex-wrap gap-2">
                        {selectedArticle.technologies.map((techName) => (
                          <span
                            key={`${selectedArticle.id}-${techName}`}
                            className="inline-flex items-center gap-1.rounded-full border border-blue-200/70 bg-blue-50 px-2 py-0.5 text-xs text-blue-700"
                          >
                            <Tag className="h-3 w-3" />
                            {techName}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-2 text-xs opacity-70">No mapped technologies yet.</p>
                    )}
                  </div>

                  <a
                    href={selectedArticle.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-2 text-xs text-blue-600 transition hover:text-blue-700"
                  >
                    Open source
                  </a>
                </>
              ) : (
                <p className="text-sm.opacity-70">Select an article to see saved AI context.</p>
              )}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

function BrainIcon() {
  const { resolvedTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const isDark = mounted && resolvedTheme === "dark";

  return (
    <span className={`inline-flex h-8 w-8 items-center justify-center rounded-xl ${isDark ? "bg-blue-500/10 text-blue-200" : "bg-blue-100 text-blue-600"}`}>
      <Sparkles className="h-4 w-4" />
    </span>
  );
}
