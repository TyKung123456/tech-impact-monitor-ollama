from pathlib import Path
text = Path('app/dashboard/page.tsx').read_text(encoding='utf-8')
needle = '{loading && ('
pos = text.find(needle)
print('position:', pos)
if pos != -1:
    snippet = text[pos-10:pos + 150]
    print('context repr:', repr(snippet))
