import { defineManifest } from '@crxjs/vite-plugin';

export default defineManifest({
  manifest_version: 3,
  name: 'ATLAS — Intelligent AI Model Router',
  short_name: 'ATLAS',
  version: '0.1.0',
  description:
    'Intelligent AI Model Router for OpenAI, Google Gemini, and Anthropic Claude.',
  permissions: ['storage'],
  host_permissions: ['http://127.0.0.1:4000/*'],
  action: {
    default_title: 'ATLAS — Intelligent AI Model Router',
    default_popup: 'index.html',
    default_icon: {
      '16': 'src/assets/icons/icon-16.png',
      '32': 'src/assets/icons/icon-32.png',
      '48': 'src/assets/icons/icon-48.png',
      '128': 'src/assets/icons/icon-128.png',
    },
  },
  icons: {
    '16': 'src/assets/icons/icon-16.png',
    '32': 'src/assets/icons/icon-32.png',
    '48': 'src/assets/icons/icon-48.png',
    '128': 'src/assets/icons/icon-128.png',
  },
  background: {
    service_worker: 'src/background/index.ts',
    type: 'module',
  },
});
