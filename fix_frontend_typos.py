from pathlib import Path
path = Path(r"frontend/components/TechImpactMonitor.tsx")
text = path.read_text(encoding="utf-8")
text = text.replace("motion.div key(article.id)", "motion.div key={article.id}")
text = text.replace(
    "                        {selectedArticle.technologies.map((techName) => (\n                          <span\n                            key={`${selectedArticle.id}-${techName}`}\n                            className=\"inline-flex items-center gap-1 rounded-full border border-blue-200/70 bg-blue-50 px-2 py-0.5 text-xs text-blue-700\"\n                          >\n                            <Tag className=\"h-3 w-3\" />\n                            {techName}\n                        </span>\n                      ))",
    "                        {selectedArticle.technologies.map((techName) => (\n                          <span\n                            key={`${selectedArticle.id}-${techName}`}\n                            className=\"inline-flex items-center gap-1 rounded-full border border-blue-200/70 bg-blue-50 px-2 py-0.5 text-xs text-blue-700\"\n                          >\n                            <Tag className=\"h-3 w-3\" />\n                            {techName}\n                          </span>\n                        ))}"
)
path.write_text(text, encoding="utf-8")
