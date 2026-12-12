import { spawn, execFile, type ChildProcess } from 'node:child_process';
import { mkdir } from 'node:fs/promises';
import type { MeetingTarget, Platform } from '#protocol';
import type { MeetingDriver } from './types.ts';

/**
 * Real driver: runs Chromium full-screen on the TV and drives it through the
 * Chrome DevTools Protocol (CDP) on a loopback-only port. Each platform's web
 * client is opened in the same kiosk window; mic/camera are toggled with the
 * platform's own keyboard shortcuts.
 *
 * STATUS: written against the platforms' documented shortcuts, NOT yet tested
 * on real hardware. See docs/roadmap.md (M1).
 */

const ALT = 1;
const CTRL = 2;
const SHIFT = 8;

interface Shortcut {
  key: string;
  code: string;
  keyCode: number;
  modifiers?: number;
}

const SHORTCUTS: Record<Platform, { mic?: Shortcut; camera?: Shortcut }> = {
  zoom: { mic: { key: 'a', code: 'KeyA', keyCode: 65, modifiers: ALT }, camera: { key: 'v', code: 'KeyV', keyCode: 86, modifiers: ALT } },
  meet: { mic: { key: 'd', code: 'KeyD', keyCode: 68, modifiers: CTRL }, camera: { key: 'e', code: 'KeyE', keyCode: 69, modifiers: CTRL } },
  teams: {
    mic: { key: 'M', code: 'KeyM', keyCode: 77, modifiers: CTRL | SHIFT },
    camera: { key: 'O', code: 'KeyO', keyCode: 79, modifiers: CTRL | SHIFT },
  },
  jitsi: { mic: { key: 'm', code: 'KeyM', keyCode: 77 }, camera: { key: 'v', code: 'KeyV', keyCode: 86 } },
  webex: {},
};

export interface ChromiumDriverOptions {
  chromiumPath: string;
  debugPort: number;
  /** Page shown on the TV when no meeting is running. */
  homeUrl: string;
  profileDir: string;
}

export class ChromiumDriver implements MeetingDriver {
  readonly name = 'chromium';
  onCallEnded?: (reason: string) => void;

  private readonly options: ChromiumDriverOptions;
  private browser?: ChildProcess;
  private socket?: WebSocket;
  private nextId = 1;
  private readonly pending = new Map<number, { resolve: (v: unknown) => void; reject: (e: Error) => void }>();
  private platform?: Platform;
  private micMuted = false;
  private cameraOff = false;

  constructor(options: ChromiumDriverOptions) {
    this.options = options;
  }

  async start(): Promise<void> {
    await mkdir(this.options.profileDir, { recursive: true });
    this.browser = spawn(
      this.options.chromiumPath,
      [
        '--kiosk',
        '--noerrdialogs',
        '--disable-infobars',
        '--no-first-run',
        '--disable-session-crashed-bubble',
        '--autoplay-policy=no-user-gesture-required',
        // The room has no one to click "Allow camera": grant media access automatically.
        '--use-fake-ui-for-media-stream',
        '--remote-debugging-address=127.0.0.1',
        `--remote-debugging-port=${this.options.debugPort}`,
        `--user-data-dir=${this.options.profileDir}`,
        this.options.homeUrl,
      ],
      { stdio: 'ignore' },
    );
    this.browser.on('exit', (code) => {
      this.socket = undefined;
      if (this.platform) this.onCallEnded?.(`Browser exited (code ${code ?? 'unknown'})`);
    });
    await this.connect();
  }

  private async connect(): Promise<void> {
    const deadline = Date.now() + 15_000;
    while (Date.now() < deadline) {
      try {
        const res = await fetch(`http://127.0.0.1:${this.options.debugPort}/json/list`);
        const targets = (await res.json()) as Array<{ type: string; webSocketDebuggerUrl?: string }>;
        const page = targets.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
        if (page?.webSocketDebuggerUrl) {
          await this.openSocket(page.webSocketDebuggerUrl);
          await this.send('Page.enable');
          return;
        }
      } catch {
        // Browser not ready yet.
      }
      await new Promise((r) => setTimeout(r, 300));
    }
    throw new Error('Could not connect to Chromium (DevTools port did not answer).');
  }

  private openSocket(url: string): Promise<void> {
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(url);
      ws.addEventListener('open', () => {
        this.socket = ws;
        resolve();
      });
      ws.addEventListener('error', () => reject(new Error('DevTools WebSocket error')));
      ws.addEventListener('message', (event) => {
        const msg = JSON.parse(String(event.data)) as { id?: number; error?: { message: string }; result?: unknown };
        if (msg.id === undefined) return;
        const waiter = this.pending.get(msg.id);
        if (!waiter) return;
        this.pending.delete(msg.id);
        if (msg.error) waiter.reject(new Error(msg.error.message));
        else waiter.resolve(msg.result);
      });
    });
  }

  private send(method: string, params: Record<string, unknown> = {}): Promise<unknown> {
    const ws = this.socket;
    if (!ws) return Promise.reject(new Error('Browser is not connected.'));
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
  }

  private async press(shortcut: Shortcut): Promise<void> {
    const base = {
      key: shortcut.key,
      code: shortcut.code,
      windowsVirtualKeyCode: shortcut.keyCode,
      modifiers: shortcut.modifiers ?? 0,
    };
    await this.send('Input.dispatchKeyEvent', { ...base, type: 'keyDown' });
    await this.send('Input.dispatchKeyEvent', { ...base, type: 'keyUp' });
  }

  async join(target: MeetingTarget): Promise<void> {
    this.platform = target.platform;
    this.micMuted = false;
    this.cameraOff = false;
    await this.send('Page.navigate', { url: target.joinUrl });
    // TODO(M1): per-platform "pre-join" automation (enter room name, click Join).
  }

  async leave(): Promise<void> {
    this.platform = undefined;
    await this.send('Page.navigate', { url: this.options.homeUrl });
  }

  async setMic(muted: boolean): Promise<void> {
    const shortcut = this.platform ? SHORTCUTS[this.platform].mic : undefined;
    if (shortcut && muted !== this.micMuted) await this.press(shortcut);
    this.micMuted = muted;
  }

  async setCamera(off: boolean): Promise<void> {
    const shortcut = this.platform ? SHORTCUTS[this.platform].camera : undefined;
    if (shortcut && off !== this.cameraOff) await this.press(shortcut);
    this.cameraOff = off;
  }

  async setVolume(volume: number): Promise<void> {
    // PipeWire (default on Raspberry Pi OS Bookworm, Debian 13, Ubuntu 24.04).
    await new Promise<void>((resolve, reject) => {
      execFile('wpctl', ['set-volume', '@DEFAULT_AUDIO_SINK@', `${volume}%`], (err) => (err ? reject(err) : resolve()));
    });
  }

  async stop(): Promise<void> {
    this.socket?.close();
    this.browser?.kill('SIGTERM');
  }
}
