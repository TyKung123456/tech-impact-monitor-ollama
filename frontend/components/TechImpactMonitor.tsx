"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import Link from "next/link";
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  ChevronDown,
  Clock,
  Cpu,
  LayoutDashboard,
  Link2,
  Loader2,
  Menu,
  Newspaper,
  Search,
  Shield,
  Sparkles,
  Tag,
  X,
} from "lucide-react";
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


type CategoryOption = {
  value: string;
  label: string;
};

const GENERAL_TECH_LABEL = "General (uncategorized)";
const PAGE_SIZE = 12;
const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:6969";
const IMPACT_CATEGORY_OPTIONS: CategoryOption[] = [
  { value: "high", label: "High Impact" },
  { value: "medium", label: "Medium Impact" },
  { value: "low", label: "Low Impact" },
];

function normalizeTechnologyName(value?: string | null): string | null {
  if (typeof value !== "string") {
    return null;
  }
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function getFriendlyTechnologyLabel(value?: string | null): string | null {
  const normalized = normalizeTechnologyName(value);
  if (!normalized) {
    return null;
  }
  if (normalized.toLowerCase() === "unknown") {
    return GENERAL_TECH_LABEL;
  }
  return normalized;
}

function buildFriendlyTechnologyList(names?: Array<string | null> | null): string[] {
  const result: string[] = [];
  const seen = new Set<string>();
  (names ?? []).forEach((name) => {
    const label = getFriendlyTechnologyLabel(name);
    if (!label) {
      return;
    }
    const key = label.toLowerCase();
    if (seen.has(key)) {
      return;
    }
    seen.add(key);
    result.push(label);
  });
  return result;
}

function getFriendlySourceLabel(value?: string | null): string {
  const normalized = normalizeTechnologyName(value);
  if (!normalized) {
    return "Unknown source";
  }
  if (normalized.toLowerCase() === "unknown") {
    return "Unknown source";
  }
  return normalized;
}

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

const sortOptions: Array<{ value: SortOption; label: string }> = [
  { value: "impact_desc", label: "Impact - High to Low" },
  { value: "impact_asc", label: "Impact - Low to High" },
  { value: "published_desc", label: "Published - Newest" },
  { value: "published_asc", label: "Published - Oldest" },
];

export default function TechImpactMonitor() {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<string | null>(null);
  const [categoryOpen, setCategoryOpen] = useState(false);
  const [sortOpen, setSortOpen] = useState(false);
  const [categoryQuery, setCategoryQuery] = useState("");
  const categoryMenuRef = useRef<HTMLDivElement | null>(null);
  const categorySearchRef = useRef<HTMLInputElement | null>(null);
  const sortMenuRef = useRef<HTMLDivElement | null>(null);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [articles, setArticles] = useState<Article[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedArticle, setSelectedArticle] = useState<Article | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showNavMenu, setShowNavMenu] = useState(false);
  const navMenuRef = useRef<HTMLDivElement | null>(null);

  const [highImpactNotifications, setHighImpactNotifications] = useState<Article[]>([]);
  const [totalHighImpactCount, setTotalHighImpactCount] = useState(0);
  const [showNotifications, setShowNotifications] = useState(false);
  const notificationRef = useRef<HTMLDivElement>(null);

  const [urlToAnalyze, setUrlToAnalyze] = useState("");
  const [singleAnalyzing, setSingleAnalyzing] = useState(false);
  const [singleAnalysisMessage, setSingleAnalysisMessage] = useState<string | null>(null);
  const [singleAnalysisResult, setSingleAnalysisResult] = useState<UrlAnalysisResponse | null>(null);
  const [showAnalyzeModal, setShowAnalyzeModal] = useState(false);
  const [batchStatus, setBatchStatus] = useState<"idle" | "loading" | "success" | "error">("idle");
  const [batchMessage, setBatchMessage] = useState<string | null>(null);

  const [sortOption, setSortOption] = useState<SortOption>("impact_desc");

  const currentAnalysis = singleAnalysisResult?.analysis;

  const handleCloseAnalyzeModal = () => setShowAnalyzeModal(false);

  const fetchArticles = useCallback(async () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (query.trim()) params.set("query", query.trim());
    if (category && IMPACT_CATEGORY_OPTIONS.some((option) => option.value === category)) {
      params.set("impact_level", category);
    }
    params.set("sort", sortOption);
    params.set("limit", PAGE_SIZE.toString());
    params.set("offset", Math.max(0, (page - 1) * PAGE_SIZE).toString());

    try {
      const res = await fetch(`${API_BASE}/articles?${params.toString()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      const data: SearchResponse = await res.json();
      setArticles(data.items);
      setTotal(data.total ?? 0);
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
      setTotal(0);
      setTotalHighImpactCount(0);
      setNotice("Unable to load articles. Try adjusting your filters.");
    } finally {
      setLoading(false);
    }
  }, [page, query, sortOption, category]);

  useEffect(() => {
    fetchArticles();
  }, [fetchArticles]);

  const handleTriggerBatchAnalysis = useCallback(async () => {
    if (batchStatus === "loading") {
      return;
    }
    setBatchStatus("loading");
    setBatchMessage("กำลังส่งงานไปยังระบบวิเคราะห์...");
    try {
      const res = await fetch(`${API_BASE}/api/v2/process-scraping/all-news`, {
        method: "POST",
      });
      if (!res.ok) {
        const detail = await res.text();
        throw new Error(detail || `HTTP ${res.status}`);
      }
      const payload = (await res.json()) as Record<string, unknown>;
      const taskId = typeof payload?.task_id === "string" ? payload.task_id : "unknown";
      setBatchStatus("success");
      setBatchMessage("Task queued: " + taskId);
    } catch (error) {
      console.error("Failed to trigger batch analysis:", error);
      const message = (error as Error).message ?? "ไม่สามารถสั่งงานวิเคราะห์ได้";
      setBatchStatus("error");
      setBatchMessage(message);
    }
  }, [batchStatus]);


  useEffect(() => {
    setPage(1);
  }, [query, sortOption, category]);

  useEffect(() => {
    if (!categoryOpen) {
      setCategoryQuery("");
    }
  }, [categoryOpen]);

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
    if (!showNavMenu) {
      return;
    }

    const handleClickOutside = (event: MouseEvent) => {
      if (!navMenuRef.current) {
        return;
      }
      if (!navMenuRef.current.contains(event.target as Node)) {
        setShowNavMenu(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [showNavMenu]);

  useEffect(() => {
    if (!showAnalyzeModal) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setShowAnalyzeModal(false);
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [showAnalyzeModal]);

  useEffect(() => {
    if (!categoryOpen) {
      return;
    }
    const handleClickOutside = (event: MouseEvent) => {
      if (!categoryMenuRef.current) {
        return;
      }
      if (!categoryMenuRef.current.contains(event.target as Node)) {
        setCategoryOpen(false);
        setCategoryQuery("");
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [categoryOpen]);

  useEffect(() => {
    if (!sortOpen) {
      return;
    }
    const handleClickOutside = (event: MouseEvent) => {
      if (!sortMenuRef.current) {
        return;
      }
      if (!sortMenuRef.current.contains(event.target as Node)) {
        setSortOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [sortOpen]);

  useEffect(() => {
    if (!categoryOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setCategoryOpen(false);
        setCategoryQuery("");
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [categoryOpen]);

  useEffect(() => {
    if (!sortOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setSortOpen(false);
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [sortOpen]);

  useEffect(() => {
    if (!categoryOpen || typeof window === "undefined") {
      return;
    }
    const id = window.setTimeout(() => {
      categorySearchRef.current?.focus();
    }, 0);
    return () => window.clearTimeout(id);
  }, [categoryOpen]);

  useEffect(() => {
    if (!selectedArticle) return;
    if (!articles.some((article) => article.id === selectedArticle.id)) {
      setSelectedArticle(null);
    }
  }, [articles, selectedArticle]);

  const filteredCategoryOptions = useMemo(() => {
    const queryValue = categoryQuery.trim().toLowerCase();
    if (!queryValue) {
      return IMPACT_CATEGORY_OPTIONS;
    }
    return IMPACT_CATEGORY_OPTIONS.filter((option) => option.label.toLowerCase().includes(queryValue));
  }, [categoryQuery]);

  const selectedCategoryLabel = useMemo(() => {
    if (!category) {
      return "Select Impact";
    }
    const match = IMPACT_CATEGORY_OPTIONS.find((option) => option.value === category);
    return match ? match.label : "Select Impact";
  }, [category]);
  const selectedSortLabel = useMemo(() => {
    const match = sortOptions.find((option) => option.value === sortOption);
    return match ? match.label : "Sort by";
  }, [sortOption]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const paginationRange = useMemo(() => {
    if (totalPages <= 7) {
      return Array.from({ length: totalPages }, (_, index) => index + 1);
    }
    if (page <= 3) {
      return [1, 2, 3, 4, "...", totalPages];
    }
    if (page >= totalPages - 2) {
      return [1, "...", totalPages - 3, totalPages - 2, totalPages - 1, totalPages];
    }
    return [1, "...", page - 1, page, page + 1, "...", totalPages];
  }, [page, totalPages]);

  const showPagination = totalPages > 1;
  const startItem = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const endItem = total === 0 ? 0 : Math.min(total, page * PAGE_SIZE);

  const handleSortSelect = (value: SortOption) => {
    setSortOption(value);
    setSortOpen(false);
    setPage(1);
  };

  const handleCategorySelect = (value: string | null) => {
    if (!value) {
      setCategory(null);
      setCategoryOpen(false);
      setCategoryQuery("");
      setPage(1);
      return;
    }
    setCategory(value);
    setCategoryOpen(false);
    setCategoryQuery("");
    setPage(1);
  };

  const handlePageChange = (nextPage: number) => {
    if (nextPage < 1 || nextPage > totalPages || nextPage === page) {
      return;
    }
    setPage(nextPage);
    if (typeof window !== "undefined") {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  const currentAnalysisTechnologies = buildFriendlyTechnologyList(currentAnalysis?.matched_technologies ?? []);
  const selectedArticleTechnologies = buildFriendlyTechnologyList(selectedArticle?.technologies ?? []);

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
          <div className="relative" ref={navMenuRef}>
            <button
              type="button"
              className="inline-flex items-center justify-center rounded-xl border border-zinc-200 p-2 text-zinc-700 transition hover:bg-zinc-100 focus:outline-none focus:ring-2 focus:ring-blue-500 dark:border-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-900"
              onClick={() => setShowNavMenu((previous) => !previous)}
              aria-label="Open navigation menu"
              aria-expanded={showNavMenu}
            >
              <Menu className="h-5 w-5" />
            </button>
            {showNavMenu && (
              <div className="absolute left-0 top-full z-50 mt-2 w-48 rounded-lg border border-zinc-200 bg-white p-2 shadow-lg dark:border-zinc-800 dark:bg-zinc-900">
                <Link
                  href="/dashboard"
                  className="flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-zinc-700 transition hover:bg-zinc-100 dark:text-zinc-200 dark:hover:bg-zinc-800"
                  onClick={() => setShowNavMenu(false)}
                >
                  <LayoutDashboard className="h-4 w-4" />
                  <span>Dashboard</span>
                </Link>
              </div>
            )}
          </div>

          <Link href="/" passHref legacyBehavior>
            <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
              <button
                type="button"
                className="flex items-center gap-2"
                onClick={() => {
                  setQuery("");
                  handleCategorySelect(null);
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

          <div className="ml-3 flex items-center gap-3">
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
                            handleCategorySelect(null);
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

            <button
              type="button"
              onClick={() => setShowAnalyzeModal(true)}
              className="inline-flex items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 text-xs font-semibold text-blue-700 transition hover:border-blue-300 hover:bg-blue-100 dark:border-blue-900 dark:bg-blue-900/40 dark:text-blue-200"
            >
              <Sparkles className="h-4 w-4" />
              <span>Analyze URL</span>
            </button>

            <button
              type="button"
              onClick={handleTriggerBatchAnalysis}
              disabled={batchStatus === "loading"}
              className="inline-flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700 transition hover:border-emerald-300 hover:bg-emerald-100 focus:outline-none focus:ring-2 focus:ring-emerald-300 disabled:cursor-not-allowed disabled:opacity-70 dark:border-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-200 dark:hover:bg-emerald-900/30 dark:focus:ring-emerald-700"
            >
              {batchStatus === "loading" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Cpu className="h-4 w-4" />}
              <span>วิเคราะห์ข่าวทั้งหมด</span>
            </button>

            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl grid-cols-12 gap-6 px-4 py-6">
        <div className="col-span-12 lg:col-span-8">
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                className={`rounded-2xl border px-3 py-1 text-xs transition-colors ${
                  category === null
                    ? "border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-900"
                    : "border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
                }`}
                onClick={() => handleCategorySelect(null)}
              >
                All
              </button>
            </div>

            <div className="ml-auto flex flex-wrap items-center justify-end gap-2 md:gap-3">
              <div className="flex w-full flex-col gap-1 sm:w-64">
                <span className="uppercase tracking-wide text-xs font-semibold text-zinc-600 dark:text-zinc-300">Impact level</span>
                <div className="relative" ref={categoryMenuRef}>
                  <button
                    type="button"
                    className={`flex w-full items-center justify-between gap-2 rounded-2xl border border-zinc-200 bg-white px-3 py-2 text-xs font-semibold text-zinc-600 shadow-sm transition focus:outline-none focus:ring-2 focus:ring-blue-200 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 ${
                      categoryOpen ? "border-blue-500 ring-2 ring-blue-100 dark:ring-blue-800/40" : ""
                    }`}
                    onClick={() => setCategoryOpen((previous) => !previous)}
                    aria-haspopup="listbox"
                    aria-expanded={categoryOpen}
                  >
                    <span className="truncate">{selectedCategoryLabel}</span>
                    <ChevronDown className={`h-4 w-4 transition-transform ${categoryOpen ? "rotate-180" : ""}`} />
                  </button>
                  {categoryOpen && (
                    <div className="absolute right-0 z-30 mt-2 w-64 max-w-xs overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-xl dark:border-zinc-700 dark:bg-zinc-900">
                      <div className="border-b border-zinc-200 p-2 dark:border-zinc-800">
                        <input
                          ref={categorySearchRef}
                          value={categoryQuery}
                          onChange={(event) => setCategoryQuery(event.target.value)}
                          placeholder="Search impact levels"
                          className="w-full rounded-lg border border-zinc-200 bg-white px-2 py-1 text-xs outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 dark:border-zinc-700 dark:bg-zinc-950"
                          type="search"
                        />
                      </div>
                      <div className="max-h-56 overflow-y-auto py-1">
                        {category && (
                          <button
                            type="button"
                            className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs transition hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
                            onClick={() => handleCategorySelect(null)}
                          >
                            <span className="truncate">Clear filter</span>
                            <CheckCircle2 className="h-4 w-4 shrink-0 text-blue-500 dark:text-blue-300" />
                          </button>
                        )}
                        {filteredCategoryOptions.map((option) => {
                          const isActive = category === option.value;
                          return (
                            <button
                              key={option.value}
                              type="button"
                              className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs transition ${
                                isActive
                                  ? "bg-blue-50/80 text-blue-600 dark:bg-blue-900/30 dark:text-blue-200"
                                  : "hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
                              }`}
                              onClick={() => handleCategorySelect(option.value)}
                            >
                              <span className="truncate">{option.label}</span>
                              {isActive && <CheckCircle2 className="h-4 w-4 shrink-0 text-blue-500 dark:text-blue-300" />}
                            </button>
                          );
                        })}
                        {filteredCategoryOptions.length === 0 && (
                          <div className="px-3 py-2 text-xs text-zinc-500 dark:text-zinc-400">No impact levels found</div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <div className="flex w-full flex-col gap-1 sm:w-56">
                <span className="uppercase tracking-wide text-xs font-semibold text-zinc-600 dark:text-zinc-300">Sort by</span>
                <div className="relative" ref={sortMenuRef}>
                  <button
                    type="button"
                    className={`flex w-full items-center justify-between gap-2 rounded-2xl border border-zinc-200 bg-white px-3 py-2 text-xs font-semibold text-zinc-600 shadow-sm transition focus:outline-none focus:ring-2 focus:ring-blue-200 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 ${
                      sortOpen ? "border-blue-500 ring-2 ring-blue-100 dark:ring-blue-800/40" : ""
                    }`}
                    onClick={() => setSortOpen((previous) => !previous)}
                    aria-haspopup="listbox"
                    aria-expanded={sortOpen}
                  >
                    <span className="truncate">{selectedSortLabel}</span>
                    <ChevronDown className={`h-4 w-4 transition-transform ${sortOpen ? "rotate-180" : ""}`} />
                  </button>
                  {sortOpen && (
                    <div className="absolute right-0 z-30 mt-2 w-56 overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-xl dark:border-zinc-700 dark:bg-zinc-900">
                      <div className="py-1">
                        {sortOptions.map((option) => {
                          const isActive = option.value === sortOption;
                          return (
                            <button
                              key={option.value}
                              type="button"
                              className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs transition ${
                                isActive
                                  ? "bg-blue-50/80 text-blue-600 dark:bg-blue-900/30 dark:text-blue-200"
                                  : "hover:bg-zinc-100 dark:hover:bg-zinc-800/60"
                              }`}
                              onClick={() => handleSortSelect(option.value)}
                            >
                              <span className="truncate">{option.label}</span>
                              {isActive && <CheckCircle2 className="h-4 w-4 shrink-0 text-blue-500 dark:text-blue-300" />}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              </div>
          </div>
          </div>

          {batchMessage && (
            <div
              className={`mb-4 flex items-center gap-2 rounded-lg px-3 py-2 text-xs ${
                batchStatus === "error"
                  ? "border border-red-200 bg-red-50 text-red-600 dark:border-red-900/40 dark:bg-red-900/20 dark:text-red-200"
                  : "border border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900/40 dark:bg-emerald-900/20 dark:text-emerald-200"
              }`}
            >
              {batchStatus === "loading" ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : batchStatus === "error" ? (
                <AlertTriangle className="h-4 w-4" />
              ) : (
                <Cpu className="h-4 w-4" />
              )}
              <span>
                {batchStatus === "loading" ? "กำลังส่งงานไปยังระบบวิเคราะห์..." : batchMessage}
              </span>
            </div>
          )}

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
              const cardTechnologies = buildFriendlyTechnologyList(article.technologies);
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
                        {getFriendlySourceLabel(article.source)}
                      </span>
                      <ImpactBadge score={article.impact_score} size="sm" />
                    </div>
                    <h3 className="mt-2 font-semibold leading-snug">{article.title}</h3>
                    <p className="mt-2 line-clamp-2 text-sm opacity-80">{article.reason || "No AI summary yet."}</p>
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      {cardTechnologies.map((techLabel) => (
                        <span
                          key={`${article.id}-${techLabel}`}
                          className="inline-flex items-center gap-1 rounded-full border border-zinc-200 px-2 py-0.5 text-xs dark:border-zinc-800"
                        >
                          <Tag className="h-3 w-3" />
                          {techLabel}
                        </span>
                      ))}
                    </div>
                  </a>
                </motion.div>
              );
            })}
          </div>
          {showPagination && (
            <div className="mt-6 flex flex-col items-center gap-3">
              <div className="flex flex-wrap items-center gap-1">
                <button
                  type="button"
                  className="inline-flex items-center rounded-full border border-zinc-200 px-3 py-1 text-xs font-medium text-zinc-600 transition hover:bg-zinc-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800/60"
                  onClick={() => handlePageChange(page - 1)}
                  disabled={page === 1}
                >
                  Previous
                </button>
                {paginationRange.map((item, index) => {
                  if (typeof item === "number") {
                    const isActive = item === page;
                    return (
                      <button
                        key={item}
                        type="button"
                        className={`inline-flex h-8 w-8 items-center justify-center rounded-full text-xs font-semibold transition ${
                          isActive
                            ? "bg-blue-600 text-white shadow-sm"
                            : "border border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800/60"
                        }`}
                        onClick={() => handlePageChange(item)}
                      >
                        {item}
                      </button>
                    );
                  }
                  return (
                    <span key={`ellipsis-${index}`} className="px-2 text-xs text-zinc-400">
                      ...
                    </span>
                  );
                })}
                <button
                  type="button"
                  className="inline-flex items-center rounded-full border border-zinc-200 px-3 py-1 text-xs font-medium text-zinc-600 transition hover:bg-zinc-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800/60"
                  onClick={() => handlePageChange(page + 1)}
                  disabled={page === totalPages}
                >
                  Next
                </button>
              </div>
              <div className="text-xs text-zinc-500 dark:text-zinc-400">
                Showing {startItem}-{endItem} of {total} articles
              </div>
            </div>
          )}
        </div>

        <div className="col-span-12 space-y-4 lg:col-span-4">
          <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-zinc-950 lg:sticky lg:top-24">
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
                        {getFriendlySourceLabel(selectedArticle.source)}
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
                    <p className="text-sm opacity-70">No AI summary stored for this article yet.</p>
                  )}

                  <div>
                    <div className="text-xs font-semibold uppercase opacity-70">Technologies</div>
                    {selectedArticleTechnologies.length ? (
                      <div className="mt-2 flex flex-wrap gap-2">
                        {selectedArticleTechnologies.map((techLabel) => (
                          <span
                            key={`${selectedArticle?.id ?? "selected"}-${techLabel}`}
                            className="inline-flex items-center gap-1 rounded-full border border-blue-200/70 bg-blue-50 px-2 py-0.5 text-xs text-blue-700 dark:border-blue-900/50 dark:bg-blue-900/30 dark:text-blue-200"
                          >
                            <Tag className="h-3 w-3" />
                            {techLabel}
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
                <p className="text-sm opacity-70">Select an article to see saved AI context.</p>
              )}
            </div>
          </div>
        </div>
      </main>

    {showAnalyzeModal && (
      <div
        className="fixed inset-0 z-50 flex items-center justify-center px-4 py-8"
        role="dialog"
        aria-modal="true"
      >
        <div
          className="absolute inset-0 bg-black/60 backdrop-blur-sm"
          onClick={handleCloseAnalyzeModal}
        />
        <div
          className="relative z-10 w-full max-w-xl overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-2xl dark:border-zinc-800 dark:bg-zinc-950"
          onClick={(event) => event.stopPropagation()}
        >
          <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
            <div>
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
                <Link2 className="h-3.5 w-3.5" />
                Analyze Single URL
              </div>
              <p className="text-xs text-zinc-500 dark:text-zinc-400">Gemini-powered impact summary</p>
            </div>
            <button
              type="button"
              onClick={handleCloseAnalyzeModal}
              className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-transparent text-zinc-500 transition hover:border-zinc-200 hover:text-zinc-700 dark:text-zinc-300 dark:hover:border-zinc-700 dark:hover:text-zinc-100"
              aria-label="Close analyze modal"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="px-5 py-5">
            <p className="text-xs text-zinc-500 dark:text-zinc-400">Paste a news link to generate a real-time analysis.</p>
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
                {currentAnalysis.risk_level && (
                  <div className="inline-flex items-center gap-2 rounded-full bg-orange-100 px-3 py-1 text-xs font-medium text-orange-700 dark:bg-orange-900/40 dark:text-orange-200">
                    ระดับความเสี่ยง: {currentAnalysis.risk_level}
                  </div>
                )}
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
                {currentAnalysisTechnologies.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold uppercase opacity-70">Matched technologies</div>
                    <div className="mt-1 flex flex-wrap gap-2">
                      {currentAnalysisTechnologies.map((techLabel) => (
                        <span
                          key={`analysis-${techLabel}`}
                          className="inline-flex items-center gap-1 rounded-full border border-blue-200/70 bg-blue-50 px-2 py-0.5 text-xs text-blue-700 dark:border-blue-900/50 dark:bg-blue-900/30 dark:text-blue-200"
                        >
                          <Tag className="h-3 w-3" />
                          {techLabel}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    )}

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
    <span className={`inline-flex h-8 w-8 items-center justify-center rounded-xl ${
      isDark ? "bg-blue-500/10 text-blue-200" : "bg-blue-100 text-blue-600"
    }`}>
      <Sparkles className="h-4 w-4" />
    </span>
  );
}

