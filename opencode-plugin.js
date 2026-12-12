import net from "node:net";
import os from "node:os";
import path from "node:path";
import fs from "node:fs";

export const UsageOverlay = async ({ client, directory }) => {
  const pending = new Map();
  const windows = process.platform === "win32";
  const runtime = windows ? process.env.LOCALAPPDATA : (process.env.XDG_RUNTIME_DIR || `/tmp/ai-usage-overlay-${os.userInfo().uid}`);
  const directoryPath = path.join(runtime, "ai-usage-overlay");

  return {
    event: async ({ event }) => {
      const item = event.properties;
      if (event.type === "permission.replied") {
        const socket = pending.get(item.requestID);
        if (socket) socket.destroy();
        pending.delete(item.requestID);
        return;
      }
      if (event.type !== "permission.asked" || !item?.id || pending.has(item.id)) return;

      let endpoint;
      try {
        endpoint = windows ? JSON.parse(fs.readFileSync(path.join(directoryPath, "approvals-endpoint.json"), "utf8")) : null;
      } catch { return; }
      const socket = windows ? net.createConnection({ host: "127.0.0.1", port: endpoint.port }) : net.createConnection(path.join(directoryPath, "approvals.sock"));
      pending.set(item.id, socket);
      socket.setTimeout(110000, () => socket.destroy());
      socket.on("connect", () => socket.write(JSON.stringify({
        action: "request",
        ...(endpoint ? { token: endpoint.token } : {}),
        data: {
          provider: "OpenCode",
          session_id: item.sessionID,
          cwd: directory,
          tool_name: item.permission,
          tool_input: { patterns: item.patterns, metadata: item.metadata },
        },
      }) + "\n"));
      let buffer = "";
      socket.on("data", (chunk) => {
        buffer += chunk.toString();
        if (!buffer.includes("\n")) return;
        let decision;
        try { decision = JSON.parse(buffer).decision; } catch { socket.destroy(); return; }
        socket.destroy();
        if (decision !== "allow" && decision !== "deny") return;
        const reply = decision === "allow" ? "once" : "reject";
        const respond = async () => {
          if (client.permission?.reply) {
            return client.permission.reply({ requestID: item.id, directory, reply });
          }
          return client.postSessionIdPermissionsPermissionId({
            path: { id: item.sessionID, permissionID: item.id },
            query: { directory },
            body: { response: reply },
          });
        };
        respond().then(result => {
          if (result?.error) console.error("OpenCode could not apply the overlay decision");
        }).catch(() => console.error("OpenCode permission request disconnected"));
      });
      socket.on("error", () => {});
      socket.on("close", () => pending.delete(item.id));
    },
  };
};
