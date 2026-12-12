import { hostname } from 'node:os';

export interface AgentConfig {
  host: string;
  port: number;
  roomId: string;
  roomName: string;
  /** Optional PIN that controllers must send to change anything. */
  pin?: string;
  driver: 'simulated' | 'chromium';
  jitsiDomains: string[];
  chromiumPath: string;
  chromiumDebugPort: number;
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): AgentConfig {
  const port = Number(env.OPENROOM_PORT ?? 8080);
  if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error(`Invalid OPENROOM_PORT: ${env.OPENROOM_PORT}`);
  const driver = env.OPENROOM_DRIVER ?? 'simulated';
  if (driver !== 'simulated' && driver !== 'chromium') throw new Error(`Invalid OPENROOM_DRIVER: ${driver}`);
  const pin = env.OPENROOM_PIN?.trim();
  if (pin !== undefined && pin !== '' && !/^\d{4,8}$/.test(pin)) throw new Error('OPENROOM_PIN must be 4 to 8 digits.');
  return {
    host: env.OPENROOM_HOST ?? '127.0.0.1',
    port,
    roomId: env.OPENROOM_ROOM_ID ?? hostname(),
    roomName: env.OPENROOM_ROOM_NAME ?? 'Salle de réunion',
    ...(pin ? { pin } : {}),
    driver,
    jitsiDomains: (env.OPENROOM_JITSI_DOMAINS ?? '').split(',').map((d) => d.trim()).filter(Boolean),
    chromiumPath: env.OPENROOM_CHROMIUM_PATH ?? 'chromium',
    chromiumDebugPort: Number(env.OPENROOM_CHROMIUM_DEBUG_PORT ?? 9222),
  };
}
