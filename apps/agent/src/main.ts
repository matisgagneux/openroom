import { fileURLToPath } from 'node:url';
import { dirname, join, resolve } from 'node:path';
import { homedir } from 'node:os';
import { loadConfig } from './config.ts';
import { Room } from './room.ts';
import { createAgentServer, staticRootsFrom } from './server.ts';
import { SimulatedDriver } from './drivers/simulated.ts';
import { ChromiumDriver } from './drivers/chromium.ts';
import type { MeetingDriver } from './drivers/types.ts';

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');
const config = loadConfig();
const localUrl = `http://127.0.0.1:${config.port}`;

const driver: MeetingDriver =
  config.driver === 'chromium'
    ? new ChromiumDriver({
        chromiumPath: config.chromiumPath,
        debugPort: config.chromiumDebugPort,
        homeUrl: `${localUrl}/display/`,
        profileDir: join(homedir(), '.local/share/openroom/chromium'),
      })
    : new SimulatedDriver();

const room = new Room({ id: config.roomId, name: config.roomName, version: '0.1.0' }, driver, {
  jitsiDomains: config.jitsiDomains,
});

const server = createAgentServer({ room, staticRoots: staticRootsFrom(repoRoot), ...(config.pin ? { pin: config.pin } : {}) });

server.listen(config.port, config.host, async () => {
  console.log(`OpenRoom agent "${config.roomName}" listening on http://${config.host}:${config.port}`);
  console.log(`  table controller: http://${config.host}:${config.port}/controller/`);
  console.log(`  TV display:       http://${config.host}:${config.port}/display/`);
  console.log(`  driver:           ${driver.name}${config.pin ? ' (PIN required)' : ' (no PIN: set OPENROOM_PIN)'}`);
  try {
    await driver.start();
  } catch (err) {
    console.error('Driver failed to start:', err);
    process.exitCode = 1;
    server.close();
  }
});

for (const signal of ['SIGINT', 'SIGTERM'] as const) {
  process.on(signal, async () => {
    await driver.stop().catch(() => undefined);
    server.close(() => process.exit(0));
  });
}
