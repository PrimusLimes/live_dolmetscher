import { defineConfig } from '#q-app';

export default defineConfig(function (/* ctx */) {
  return {
    boot: [],

    css: ['app.css'],

    extras: ['roboto-font', 'material-icons'],

    build: {
      target: {
        browser: ['es2022', 'firefox115', 'chrome115', 'safari14'],
        node: 'node20',
        electron: '26.0.0'
      },
      typescript: {
        strict: true,
        vueTsc: true
      },
      vueRouterMode: 'history',
      extendViteConf(viteConf) {
        // Die Standard-Aliase von Quasar werden hier nicht überschrieben.
      }
    },

    devServer: {
      open: false,
      port: 9000
    },

    framework: {
      config: {
        dark: 'auto',
        brand: {
          primary: '#1565c0',
          secondary: '#00897b',
          accent: '#7b1fa2',
          positive: '#2e7d32',
          negative: '#c62828',
          info: '#0277bd',
          warning: '#f9a825'
        }
      },
      iconSet: 'material-icons',
      plugins: ['Notify', 'Dark', 'Dialog']
    },

    animations: 'all',

    electron: {
      packager: {
        // Linux kann native Fenstericons nicht zuverlässig aus app.asar laden.
        extraResource: 'src-electron/electron-assets/icons/icon.png'
      },
      builder: {
        appId: 'de.livedolmetscher.app',
        // Releases werden über Forgejo Actions veröffentlicht, nicht über electron-builder.
        publish: null,
        extraResources: [
          {
            from: 'electron-assets/icons/icon.png',
            to: 'icon.png'
          }
        ],
        linux: {
          target: ['AppImage'],
          category: 'Utility',
          icon: 'electron-assets/icons/icon.png',
          syncDesktopName: true,
          desktop: {
            entry: {
              StartupWMClass: 'de.livedolmetscher.app'
            }
          }
        }
      }
    }
  };
});
