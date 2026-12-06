// Формируем локальный SVG-спрайт из официальной библиотеки Lucide.
import { createRequire } from 'node:module';
import fs from 'node:fs';
const require = createRequire(import.meta.url);
const lucide = require(process.env.LUCIDE_PACKAGE || 'lucide');
const icons = {
  dashboard: 'LayoutDashboard', building: 'Building2', list: 'ListFilter',
  chart: 'ChartNoAxesCombined', search: 'Search', book: 'BookOpen',
  brain: 'BrainCircuit', database: 'Database', report: 'FileChartColumn',
  flask: 'FlaskConical', folder: 'FolderOpen', user: 'UserRound',
  message: 'MessageSquare', settings: 'Settings', logout: 'LogOut',
  menu: 'Menu', close: 'X', next: 'ChevronRight', previous: 'ChevronLeft',
  download: 'Download', calendar: 'CalendarDays', help: 'CircleHelp',
  info: 'Info', shield: 'ShieldCheck', up: 'ArrowUpRight', down: 'ArrowDownRight',
  upload: 'Upload', check: 'Check', alert: 'TriangleAlert', file: 'FileText',
  refresh: 'RefreshCw', dot: 'CircleDot', filter: 'SlidersHorizontal'
};
const escape = s => String(s).replaceAll('&', '&amp;').replaceAll('"', '&quot;');
const contents = Object.entries(icons).map(([id, name]) => {
  const nodes = lucide[name];
  if (!Array.isArray(nodes)) throw new Error(`Не найдена иконка ${name}`);
  return `<symbol id="${id}" viewBox="0 0 24 24">${nodes.map(([tag, attrs]) => `<${tag} ${Object.entries(attrs).map(([key, value]) => `${key}="${escape(value)}"`).join(' ')}/>`).join('')}</symbol>`;
});
fs.writeFileSync(new URL('../eduquality/static/icons.svg', import.meta.url),
  `<svg xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">\n${contents.join('\n')}\n</svg>\n`);
