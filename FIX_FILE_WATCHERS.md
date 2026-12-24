# Fix: ENOSPC File Watcher Error

## Problem
```
file watcher error: ENOSPC: System limit for number of file watchers reached
```

This happens when your system's inotify watch limit is too low for the number of files Vite needs to watch.

## Solutions

### Option 1: Increase inotify limit (Permanent - Recommended)

Run these commands in your terminal:

```bash
# Check current limit
cat /proc/sys/fs/inotify/max_user_watches

# Increase limit temporarily (until reboot)
sudo sysctl fs.inotify.max_user_watches=524288

# Make it permanent
echo fs.inotify.max_user_watches=524288 | sudo tee -a /etc/sysctl.conf
sudo sysctl -p
```

### Option 2: Reduce watched files

Add to `vite.config.ts`:

```typescript
export default defineConfig({
  server: {
    watch: {
      usePolling: true, // Use polling instead of watchers
      interval: 1000,   // Poll every 1 second
    },
  },
  // ... rest of config
});
```

**Note:** This will make hot reload slower but doesn't require sudo.

### Option 3: Exclude node_modules from watch

Already done in most configs, but verify in `vite.config.ts`:

```typescript
export default defineConfig({
  server: {
    watch: {
      ignored: ['**/node_modules/**', '**/dist/**']
    }
  }
});
```

### Option 4: Close other file watchers

Close other apps that watch files:
- IDEs (VSCode, WebStorm)
- Dropbox, Google Drive
- Other dev servers

## Recommended Solution

**For development:** Use Option 1 (increase limit)

```bash
sudo sysctl fs.inotify.max_user_watches=524288
echo fs.inotify.max_user_watches=524288 | sudo tee -a /etc/sysctl.conf
```

**If no sudo access:** Use Option 2 (polling)

## Verify Fix

After applying fix:

```bash
# Check new limit
cat /proc/sys/fs/inotify/max_user_watches

# Restart Vite
cd frontend
npm run dev
```

## Additional Info

- Default limit: usually 8192
- Recommended: 524288
- Large projects (like yours with node_modules) need higher limits
- Polling uses more CPU but always works
