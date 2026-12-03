export function messagesForStorage(messages, stripUserScreenshots = false) {
  return messages.map((message) => {
    const saved = { ...message };
    if (stripUserScreenshots && saved.screenshotUrl?.length > 500) saved.screenshotUrl = "[Image Attached]";
    if (saved.ticketDraft) {
      saved.ticketDraft = { ...saved.ticketDraft };
      for (const key of ["screenshort", "Screenshot", "screenshot"]) {
        const value = saved.ticketDraft[key];
        if (typeof value === "string" && value.startsWith("data:image/")) {
          const name = value.match(/;name=([^;]+);base64,/i)?.[1];
          try {
            saved.ticketDraft[key] = name ? decodeURIComponent(name) : "Screenshot";
          } catch {
            saved.ticketDraft[key] = name;
          }
        }
      }
      saved.text = saved.text?.replace(/<img\b[^>]*src="data:image\/[^"]*"[^>]*>/gi, "[Image Attached]");
    }
    return saved;
  });
}
