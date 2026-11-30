// Hissetarama: Telegram -> GitHub köprüsü (Cloudflare Worker)
// Telegram'a yazdığınız komut gelince GitHub'daki tarama iş akışını hemen başlatır.
// Gerekli değişkenler (Cloudflare > Worker > Settings > Variables and Secrets):
//   TELEGRAM_TOKEN (Secret), GITHUB_TOKEN (Secret), CHAT_ID (Text)
const REPO = "talubey1/taramabotu";
const WORKFLOW = "tarama.yml";
const GIZLI_YOL = "/tg-f0bce59e7eb64868997ba1f2";   // tahmin edilemez adres; değiştirmeyin
const KOMUTLAR = ["start", "tarama", "tara", "durum", "drum", "yardim", "yardım", "help"];
const YARDIM = "Komutlar:\n/start — tüm piyasaları tara ve sonucu gönder\n/tara SEMBOL — tek sembol (ör. /tara THYAO, /tara BTC)\n/durum — son taramanın özeti\n/yardim — bu liste";

async function tg(env, text) {
  await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/sendMessage`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ chat_id: env.CHAT_ID, text }),
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Bir kez açılır: Telegram'a mesajları bu adrese göndermesini söyler.
    if (url.pathname === GIZLI_YOL + "/kurulum") {
      const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/setWebhook`, {
        method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ url: url.origin + GIZLI_YOL, allowed_updates: ["message"], drop_pending_updates: true }),
      });
      const sonuc = await r.json().catch(() => ({}));
      return new Response(sonuc.ok ? "Kurulum tamam: Telegram bota bağlandı. Bu sayfayı kapatabilirsiniz."
                                   : "Kurulum başarısız: " + JSON.stringify(sonuc),
                          { headers: { "content-type": "text/plain; charset=utf-8" } });
    }
    if (url.pathname !== GIZLI_YOL || request.method !== "POST") return new Response("ok");

    const update = await request.json().catch(() => ({}));
    const msg = update.message || {};
    const chat = String((msg.chat || {}).id || "");
    const text = (msg.text || "").trim();
    if (!text || chat !== String(env.CHAT_ID)) return new Response("ok"); // sadece sizin mesajlarınız

    const komut = text.split(/\s+/)[0].split("@")[0].toLowerCase().replace(/^\//, "");
    if (!KOMUTLAR.includes(komut)) { await tg(env, "Anlamadım.\n" + YARDIM); return new Response("ok"); }
    if (["yardim", "yardım", "help"].includes(komut)) { await tg(env, YARDIM); return new Response("ok"); }

    const temiz = text.replace(/[^\p{L}\p{N}\/ ._-]/gu, "").slice(0, 60);
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
      method: "POST",
      headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: "application/vnd.github+json",
                 "User-Agent": "hissetarama-bot", "X-GitHub-Api-Version": "2022-11-28" },
      body: JSON.stringify({ ref: "main", inputs: { komut: temiz } }),
    });
    if (r.status === 204) {
      await tg(env, ["start", "tarama"].includes(komut)
        ? "⏳ Tarama başladı, sonuçlar 1-2 dakika içinde gelecek."
        : "⏳ İşleniyor, cevap 1 dakika içinde gelecek.");
    } else {
      await tg(env, `GitHub tetiklenemedi (HTTP ${r.status}). GITHUB_TOKEN'ı kontrol edin.`);
    }
    return new Response("ok");
  },
};
