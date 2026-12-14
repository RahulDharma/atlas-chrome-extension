import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest';
import { App } from '@/App';

function mockJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('ATLAS Extension UI (Mocked Backend Integration)', () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders the ATLAS brand header, Chat empty state, and backend health status', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      mockJsonResponse({
        status: 'ok',
        service: 'atlas-backend',
        environment: 'development',
        uptimeSeconds: 10,
        timestamp: new Date().toISOString(),
      }),
    );

    render(<App />);

    expect(screen.getByText('ATLAS')).toBeInTheDocument();
    expect(screen.getByText('Intelligent AI Model Router')).toBeInTheDocument();
    expect(await screen.findByText('Welcome to ATLAS')).toBeInTheDocument();
    expect(await screen.findByLabelText('Backend status: online')).toBeInTheDocument();
  });

  it('sends message to POST /api/chat and renders Gemini response with provider/model metadata', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        mockJsonResponse({
          status: 'ok',
          service: 'atlas-backend',
          environment: 'development',
          uptimeSeconds: 10,
          timestamp: new Date().toISOString(),
        }),
      )
      .mockResolvedValueOnce(
        mockJsonResponse({
          success: true,
          provider: 'gemini',
          model: 'gemini-2.5-flash',
          response: 'Promises represent eventual completion of async operations.',
        }),
      );

    render(<App />);

    const input = await screen.findByLabelText('Prompt input');
    fireEvent.change(input, { target: { value: 'Explain JavaScript promises' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    expect(screen.getByText('Explain JavaScript promises')).toBeInTheDocument();
    expect(
      await screen.findByText('Promises represent eventual completion of async operations.'),
    ).toBeInTheDocument();
    expect(screen.getByText('gemini · gemini-2.5-flash')).toBeInTheDocument();
    expect(fetchSpy).toHaveBeenCalledTimes(2);
  });

  it('prevents empty message submission', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      mockJsonResponse({ status: 'ok' }),
    );

    render(<App />);

    const input = await screen.findByLabelText('Prompt input');
    const sendBtn = screen.getByRole('button', { name: 'Send message' });

    fireEvent.change(input, { target: { value: '   ' } });
    expect(sendBtn).toBeDisabled();

    fireEvent.click(sendBtn);
    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledTimes(1); // Only initial health check
    });
  });

  it('shows loading state and prevents duplicate submissions while request is in flight', async () => {
    let resolveChat!: (value: Response) => void;
    const pendingChat = new Promise<Response>((resolve) => {
      resolveChat = resolve;
    });

    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(mockJsonResponse({ status: 'ok' }))
      .mockReturnValueOnce(pendingChat);

    render(<App />);

    const input = await screen.findByLabelText('Prompt input');
    const sendBtn = screen.getByRole('button', { name: 'Send message' });

    fireEvent.change(input, { target: { value: 'First prompt' } });
    fireEvent.click(sendBtn);

    expect(await screen.findByText('Waiting for Gemini response...')).toBeInTheDocument();
    expect(input).toBeDisabled();
    expect(sendBtn).toBeDisabled();

    // Attempt duplicate submission while loading
    fireEvent.submit(input.closest('form')!);
    expect(fetchSpy).toHaveBeenCalledTimes(2);

    resolveChat(
      mockJsonResponse({
        success: true,
        provider: 'gemini',
        model: 'gemini-2.5-flash',
        response: 'Done!',
      }),
    );

    expect(await screen.findByText('Done!')).toBeInTheDocument();
    expect(input).not.toBeDisabled();
  });

  it('displays a readable error when backend connection fails without blocking the UI', async () => {
    vi.spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockRejectedValueOnce(new TypeError('Failed to fetch'));

    render(<App />);

    expect(await screen.findByLabelText('Backend status: offline')).toBeInTheDocument();

    const input = screen.getByLabelText('Prompt input');
    fireEvent.change(input, { target: { value: 'Hello?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(/Unable to reach ATLAS backend/i);
    expect(input).not.toBeDisabled();
  });

  it('displays backend HTTP error message on non-2xx response', async () => {
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(mockJsonResponse({ status: 'ok' }))
      .mockResolvedValueOnce(
        mockJsonResponse(
          {
            status: 'error',
            code: 'PROVIDER_ERROR',
            message: 'AI provider request failed',
          },
          502,
        ),
      );

    render(<App />);

    const input = await screen.findByLabelText('Prompt input');
    fireEvent.change(input, { target: { value: 'Trigger error' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('AI provider request failed');
  });

  it('navigates to Analytics and clearly marks metrics as placeholders', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(mockJsonResponse({ status: 'ok' }));
    render(<App />);

    fireEvent.click(screen.getByRole('button', { name: /Analytics/i }));

    await waitFor(() => {
      expect(screen.getByText('Analytics Dashboard Placeholder')).toBeInTheDocument();
    });
    expect(screen.getByText('Total Requests')).toBeInTheDocument();
    expect(screen.getByText('Estimated API Cost')).toBeInTheDocument();
    expect(screen.getByText('Average Latency')).toBeInTheDocument();
    expect(screen.getByText('Model Usage')).toBeInTheDocument();
    expect(screen.getByText('Provider Comparison')).toBeInTheDocument();
  });

  it('navigates to Settings and displays all three providers as Not Connected', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(mockJsonResponse({ status: 'ok' }));
    render(<App />);

    fireEvent.click(screen.getByRole('button', { name: /Settings/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'OpenAI' })).toBeInTheDocument();
    });
    expect(screen.getByRole('heading', { name: 'Google Gemini' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Anthropic Claude' })).toBeInTheDocument();
    expect(screen.getAllByText('Not Connected')).toHaveLength(3);
  });
});
