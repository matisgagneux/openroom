/**
 * Connectors turn whatever a person typed or tapped (a link, a Zoom ID, a Meet
 * code) into a MeetingTarget the room can open. One connector per platform:
 * supporting a new platform means adding one file here plus its browser
 * automation in the agent.
 */
import type { MeetingTarget, Platform } from '#protocol';

export interface ResolveOptions {
  /** Self-hosted Jitsi / La Suite Meet domains the organisation trusts. */
  jitsiDomains?: string[];
}

export interface Connector {
  platform: Platform;
  displayName: string;
  /** false = recognised, but the room cannot join it natively (use laptop mode). */
  supported: boolean;
  /** Returns a target if this connector recognises the input, otherwise null. */
  resolve(input: string, url: URL | null, options: ResolveOptions): MeetingTarget | null;
}

export type ResolveResult =
  | { ok: true; target: MeetingTarget }
  | { ok: false; reason: 'unrecognised' | 'unsupported' | 'insecure'; message: string };

const digitsOnly = (s: string) => s.replace(/[\s-]/g, '');

function hostIs(url: URL, domain: string): boolean {
  const host = url.hostname.toLowerCase();
  return host === domain || host.endsWith(`.${domain}`);
}

function formatZoomId(id: string): string {
  if (id.length === 11) return `${id.slice(0, 3)} ${id.slice(3, 7)} ${id.slice(7)}`;
  if (id.length === 10) return `${id.slice(0, 3)} ${id.slice(3, 6)} ${id.slice(6)}`;
  return id;
}

export const zoom: Connector = {
  platform: 'zoom',
  displayName: 'Zoom',
  supported: true,
  resolve(input, url) {
    if (!url) {
      const id = digitsOnly(input);
      if (/^\d{9,11}$/.test(id)) {
        return {
          platform: 'zoom',
          meetingId: id,
          joinUrl: `https://app.zoom.us/wc/join/${id}`,
          label: `Zoom ${formatZoomId(id)}`,
        };
      }
      return null;
    }
    if (!hostIs(url, 'zoom.us') && !hostIs(url, 'zoomgov.com')) return null;
    const match = url.pathname.match(/^\/(?:j|w|s|wc\/join|wc)\/(\d{9,11})/);
    if (match?.[1]) {
      const id = match[1];
      const web = new URL(`https://app.zoom.us/wc/join/${id}`);
      const pwd = url.searchParams.get('pwd');
      if (pwd) web.searchParams.set('pwd', pwd);
      return { platform: 'zoom', meetingId: id, joinUrl: web.toString(), label: `Zoom ${formatZoomId(id)}` };
    }
    // Personal links (/my/name) and anything else on zoom.us: open as-is.
    return { platform: 'zoom', joinUrl: url.toString(), label: 'Zoom' };
  },
};

export const teams: Connector = {
  platform: 'teams',
  displayName: 'Microsoft Teams',
  supported: true,
  resolve(_input, url) {
    if (!url) return null;
    if (!hostIs(url, 'teams.microsoft.com') && !hostIs(url, 'teams.live.com') && !hostIs(url, 'teams.microsoft.us')) {
      return null;
    }
    const meetId = url.pathname.match(/^\/meet\/(\d+)/)?.[1];
    return {
      platform: 'teams',
      joinUrl: url.toString(),
      label: meetId ? `Teams ${meetId}` : 'Microsoft Teams',
      ...(meetId ? { meetingId: meetId } : {}),
    };
  },
};

const MEET_CODE = /^[a-z]{3}-[a-z]{4}-[a-z]{3}$/;

export const meet: Connector = {
  platform: 'meet',
  displayName: 'Google Meet',
  supported: true,
  resolve(input, url) {
    if (!url) {
      const code = input.toLowerCase();
      if (MEET_CODE.test(code)) {
        return { platform: 'meet', meetingId: code, joinUrl: `https://meet.google.com/${code}`, label: `Meet ${code}` };
      }
      return null;
    }
    if (url.hostname.toLowerCase() !== 'meet.google.com') return null;
    const code = url.pathname.slice(1).split('/')[0]?.toLowerCase() ?? '';
    if (!MEET_CODE.test(code)) return null;
    return { platform: 'meet', meetingId: code, joinUrl: `https://meet.google.com/${code}`, label: `Meet ${code}` };
  },
};

export const jitsi: Connector = {
  platform: 'jitsi',
  displayName: 'Jitsi Meet',
  supported: true,
  resolve(_input, url, options) {
    if (!url) return null;
    const domains = ['meet.jit.si', ...(options.jitsiDomains ?? [])].map((d) => d.toLowerCase());
    if (!domains.some((d) => hostIs(url, d))) return null;
    const room = decodeURIComponent(url.pathname.slice(1).split('/')[0] ?? '');
    if (!room) return null;
    const clean = new URL(url.toString());
    clean.hash = '';
    return { platform: 'jitsi', meetingId: room, joinUrl: clean.toString(), label: `Jitsi ${room}` };
  },
};

export const webex: Connector = {
  platform: 'webex',
  displayName: 'Webex',
  supported: false,
  resolve(_input, url) {
    if (!url || !hostIs(url, 'webex.com')) return null;
    return { platform: 'webex', joinUrl: url.toString(), label: 'Webex' };
  },
};

export const connectors: readonly Connector[] = [zoom, teams, meet, jitsi, webex];

function parseUrl(input: string): URL | null {
  const candidate = /^[a-z][a-z0-9+.-]*:/i.test(input) ? input : /\.[a-z]{2,}(\/|$)/i.test(input) ? `https://${input}` : null;
  if (!candidate) return null;
  try {
    return new URL(candidate);
  } catch {
    return null;
  }
}

/** Main entry point: what does this input mean, and can the room join it? */
export function resolveMeeting(rawInput: string, options: ResolveOptions = {}): ResolveResult {
  const input = rawInput.trim();
  const url = parseUrl(input);
  if (url && url.protocol !== 'https:') {
    return { ok: false, reason: 'insecure', message: 'Only https:// meeting links are accepted.' };
  }
  for (const connector of connectors) {
    const target = connector.resolve(input, url, options);
    if (!target) continue;
    if (!connector.supported) {
      return {
        ok: false,
        reason: 'unsupported',
        message: `${connector.displayName} can't be joined by the room yet. Use laptop mode.`,
      };
    }
    return { ok: true, target };
  }
  return { ok: false, reason: 'unrecognised', message: 'This link or meeting ID was not recognised.' };
}
