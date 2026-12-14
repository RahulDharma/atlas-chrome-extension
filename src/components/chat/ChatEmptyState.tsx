import { Compass, Cpu, ShieldCheck, Zap } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';

export function ChatEmptyState() {
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-3 py-6 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-2xl border border-indigo-500/30 bg-gradient-to-br from-indigo-500/20 via-sky-500/10 to-slate-900 text-indigo-300 shadow-inner">
        <Compass className="h-5 w-5" aria-hidden="true" />
      </div>

      <div className="mt-3 flex items-center gap-2">
        <h2 className="text-sm font-semibold tracking-tight text-slate-100">
          Welcome to ATLAS
        </h2>
        <Badge variant="accent">Phase 1</Badge>
      </div>

      <p className="mt-1.5 max-w-xs text-xs leading-relaxed text-slate-400">
        ATLAS is an Intelligent AI Model Router designed to route prompts across{' '}
        <span className="text-slate-200">OpenAI</span>,{' '}
        <span className="text-slate-200">Google Gemini</span>, and{' '}
        <span className="text-slate-200">Anthropic Claude</span> based on task fit, cost, and latency.
      </p>

      <div className="mt-4 grid w-full max-w-xs grid-cols-1 gap-2 text-left">
        <Card className="flex items-start gap-2.5 p-2.5">
          <Zap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-400" aria-hidden="true" />
          <div>
            <p className="text-[11px] font-medium text-slate-200">Local Interface Ready</p>
            <p className="text-[10px] text-slate-400">
              Test the prompt workspace layout below. No external API calls are made in Phase 1.
            </p>
          </div>
        </Card>

        <Card className="flex items-start gap-2.5 p-2.5">
          <Cpu className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-400" aria-hidden="true" />
          <div>
            <p className="text-[11px] font-medium text-slate-200">Routing Engine Upcoming</p>
            <p className="text-[10px] text-slate-400">
              Provider connectors and automatic model selection will arrive in Phase 2+.
            </p>
          </div>
        </Card>

        <Card className="flex items-start gap-2.5 p-2.5">
          <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" aria-hidden="true" />
          <div>
            <p className="text-[11px] font-medium text-slate-200">Privacy-First Foundation</p>
            <p className="text-[10px] text-slate-400">
              Minimal Manifest V3 permissions with local Chrome storage only.
            </p>
          </div>
        </Card>
      </div>
    </div>
  );
}
