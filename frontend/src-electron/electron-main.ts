import { app, BrowserWindow } from 'electron';
import { spawn, type ChildProcess } from 'child_process';
import { existsSync } from 'fs';
import path from 'path';
import os from 'os';
import { fileURLToPath } from 'url';

// needed in case process is undefined under Linux
const platform = process.platform || os.platform();
const desktopName = 'de.livedolmetscher.app';
if (platform === 'linux') {
  app.setDesktopName(desktopName);
}
const desktopIcon = platform === 'win32' ? 'icon.ico' : platform === 'darwin' ? 'icon.icns' : 'icon.png';
const currentDir = fileURLToPath(new URL('.', import.meta.url));

let mainWindow: BrowserWindow | undefined;
let backendProcess: ChildProcess | undefined;

function findRepositoryRoot(): string {
  const starts = [
    process.env.LIVE_DOLMETSCHER_REPO_ROOT,
    process.cwd(),
    currentDir
  ].filter((value): value is string => Boolean(value?.trim()));

  for (const start of starts) {
    let directory = path.resolve(start);
    for (let depth = 0; depth < 8; depth += 1) {
      if (existsSync(path.join(directory, 'backend', '__init__.py'))) {
        return directory;
      }
      const parent = path.dirname(directory);
      if (parent === directory) {
        break;
      }
      directory = parent;
    }
  }

  // Quasar dev compiles the main process to frontend/.quasar/dev-electron.
  return path.resolve(currentDir, '../../..');
}

function desktopIconPath(): string {
  if (platform === 'linux' && !process.env.DEV) {
    const bundledIcon = path.join(process.resourcesPath, 'icon.png');
    if (existsSync(bundledIcon)) {
      return bundledIcon;
    }
  }

  const iconDirectory = process.env.DEV
    ? path.resolve(findRepositoryRoot(), 'frontend/src-electron/electron-assets/icons')
    : path.resolve(currentDir, 'electron-assets/icons');
  return path.resolve(iconDirectory, desktopIcon);
}

function backendCommand(): { command: string; args: string[]; cwd: string } {
  const configured = process.env.LIVE_DOLMETSCHER_BACKEND?.trim();
  if (configured) {
    const executable = path.resolve(configured);
    if (executable.endsWith('.py')) {
      return {
        command: process.platform === 'win32' ? 'python' : 'python3',
        args: [executable],
        cwd: path.dirname(executable)
      };
    }
    return { command: executable, args: [], cwd: path.dirname(executable) };
  }

  if (process.env.DEV) {
    return {
      command: process.platform === 'win32' ? 'python' : 'python3',
      args: ['-m', 'backend'],
      cwd: findRepositoryRoot()
    };
  }

  const bundled = [
    path.join(process.resourcesPath, 'backend', 'backend'),
    path.join(process.resourcesPath, 'backend', 'backend.exe')
  ].find((candidate) => existsSync(candidate));
  if (bundled) {
    return { command: bundled, args: [], cwd: process.resourcesPath };
  }

  // Development fallback for a locally installed Python environment.  A
  // production package should provide the sidecar through the variable above
  // or through electron-builder extraResources.
  return {
    command: process.platform === 'win32' ? 'python' : 'python3',
    args: ['-m', 'backend'],
    cwd: process.env.LIVE_DOLMETSCHER_REPO_ROOT || findRepositoryRoot()
  };
}

function startBackend(): void {
  if (backendProcess && backendProcess.exitCode === null) {
    return;
  }
  const { command, args, cwd } = backendCommand();
  console.info(`Python-Backend startet mit ${command} im Verzeichnis ${cwd}`);
  backendProcess = spawn(command, args, {
    cwd,
    env: {
      ...process.env,
      HOST: '127.0.0.1',
      PORT: '8000',
      PYTHONPATH: [cwd, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter)
    },
    stdio: 'inherit'
  });
  backendProcess.on('error', (error) => {
    console.error('Python-Backend konnte nicht gestartet werden:', error.message);
  });
  backendProcess.on('exit', (code) => {
    console.info(`Python-Backend beendet (Code ${code ?? 'unbekannt'}).`);
    backendProcess = undefined;
  });
}

function stopBackend(): void {
  if (backendProcess && backendProcess.exitCode === null) {
    backendProcess.kill();
  }
  backendProcess = undefined;
}

async function waitForBackend(): Promise<void> {
  for (let attempt = 0; attempt < 20; attempt += 1) {
    try {
      const response = await fetch('http://127.0.0.1:8000/api/health');
      if (response.ok) {
        return;
      }
    } catch {
      // The sidecar may still be downloading a model or starting Uvicorn.
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  console.warn('Python-Backend ist nach 5 Sekunden nicht erreichbar; das Fenster wird trotzdem geöffnet.');
}

async function createWindow() {
  mainWindow = new BrowserWindow({
    icon: desktopIconPath(),
    width: 1100,
    height: 750,
    useContentSize: true,
    webPreferences: {
      contextIsolation: true,
      preload: path.resolve(
        currentDir,
        path.join(
          process.env.QUASAR_ELECTRON_PRELOAD_FOLDER || '',
          'electron-preload' + (process.env.QUASAR_ELECTRON_PRELOAD_EXTENSION || '')
        )
      )
    }
  });

  if (process.env.DEV) {
    await mainWindow.loadURL(process.env.APP_URL || 'http://127.0.0.1:9000');
  } else {
    await mainWindow.loadFile('index.html');
  }

  if (process.env.DEBUGGING) {
    mainWindow.webContents.openDevTools();
  } else {
    mainWindow.webContents.on('devtools-opened', () => {
      mainWindow?.webContents.closeDevTools();
    });
  }

  mainWindow.on('closed', () => {
    mainWindow = undefined;
  });
}

void app.whenReady().then(async () => {
  startBackend();
  await waitForBackend();
  return createWindow();
});

app.on('before-quit', stopBackend);
app.on('will-quit', stopBackend);

app.on('window-all-closed', () => {
  if (platform !== 'darwin') {
    app.quit();
  }
});

app.on('activate', () => {
  if (mainWindow === undefined) {
    void createWindow();
  }
});
