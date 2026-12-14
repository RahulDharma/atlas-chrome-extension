import type { ReactNode } from 'react';
import { BarChart3, MessageSquare, Settings, Compass } from 'lucide-react';
import { APP_META } from '@/configuration/appConfig';
import { NAVIGATION_ITEMS } from '@/configuration/navigation';
import { Badge } from '@/components/ui/Badge';
import { cn } from '@/utils/cn';
import type { NavigationTab } from '@/types';

interface ExtensionLayoutProps {
  activeTab: NavigationTab;
  onSelectTab: (tab: NavigationTab) => void;
  children: ReactNode;
}

const TAB_ICONS: Record<NavigationTab, typeof MessageSquare> = {
  chat: MessageSquare,
  analytics: BarChart3,
  settings: Settings,
};

export function ExtensionLayout({
  activeTab,
  onSelectTab,
  children,
}: ExtensionLayoutProps) {
  return (
    <div className="mx-auto flex h-[600px] w-full max-w-[460px] flex-col bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="flex shrink-0 items-center justify-between border-b border-slate-800/90 bg-gradient-to-r from-slate-950 via-slate-900 to-slate-950 px-4 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-indigo-500/30 bg-gradient-to-br from-indigo-500/20 to-sky-500/10 text-indigo-300">
            <Compass className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <h1 className="text-sm font-semibold tracking-tight text-slate-100">
                {APP_META.name}
              </h1>
              <Badge variant="accent" className="px-1.5 py-0 text-[10px]">
                v{APP_META.version}
              </Badge>
            </div>
            <p className="text-[11px] text-slate-400">{APP_META.subtitle}</p>
          </div>
        </div>

        <Badge variant="muted" className="text-[10px]">
          {APP_META.phase}
        </Badge>
      </header>

      {/* Navigation Tabs */}
      <nav
        aria-label="Primary navigation"
        className="grid shrink-0 grid-cols-3 gap-1 border-b border-slate-800/80 bg-slate-900/50 px-3 py-1.5"
      >
        {NAVIGATION_ITEMS.map((item) => {
          const Icon = TAB_ICONS[item.id];
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTab(item.id)}
              aria-current={isActive ? 'page' : undefined}
              className={cn(
                'flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400',
                isActive
                  ? 'bg-slate-800 text-slate-100 shadow-sm ring-1 ring-slate-700/80'
                  : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-200',
              )}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      {/* Main Content */}
      <main className="flex min-h-0 flex-1 flex-col overflow-y-auto px-4 py-3">
        {children}
      </main>
    </div>
  );
}
