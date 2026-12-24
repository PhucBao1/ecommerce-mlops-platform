// Load test theo docs/operations/slo/SLO.md, bằng k6. Chạy trong mạng compose: make loadtest [ARGS="-e HOT_VARIANT=<id>"]
// Người dùng là tài khoản sim-0001… (make simulated-users), nên mọi event và đơn mang simulated=true.
import http from "k6/http";
import { check } from "k6";
import execution from "k6/execution";
import { Counter, Trend, Rate } from "k6/metrics";

const HOT = __ENV.HOT_VARIANT;
const DURATION = __ENV.DURATION || "2m";
const lines = open("/data/replay_sessions.jsonl").split("\n").slice(0, 4000);
const productIds = [...new Set(lines.filter(Boolean).flatMap((l) => JSON.parse(l).steps.map((s) => s[1])))].slice(0, 1500);

const checkoutMs = new Trend("checkout_ms", true);
const checkoutOk = new Rate("checkout_ok");
const orders = new Counter("orders_created");
const soldOut = new Counter("orders_sold_out");

const steady = (rate, exec) => ({ executor: "constant-arrival-rate", rate, timeUnit: "1s", duration: DURATION,
  preAllocatedVUs: 20, maxVUs: 100, exec });

export const options = HOT
  ? { scenarios: { hot: { executor: "per-vu-iterations", vus: 50, iterations: 1, exec: "hot" } }, setupTimeout: "5m" }
  : {
      setupTimeout: "5m",
      scenarios: { search: steady(10, "search"), reco: steady(10, "reco"), page: steady(2, "page"), checkout: steady(2, "buy") },
      summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
      thresholds: {
        "http_req_duration{name:search}": ["p(99)<300"],
        "http_req_failed{name:search}": ["rate<0.01"],
        "http_req_duration{name:reco}": ["p(99)<150"],
        "http_req_failed{name:reco}": ["rate<0.01"],
        "http_req_duration{name:page}": ["p(95)<1000"],
        "http_req_failed{name:page}": ["rate<0.01"],
        checkout_ms: ["p(95)<1500"],
        checkout_ok: ["rate>=0.995"],
      },
    };

const json = (token, extra = {}) => ({ "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...extra });
const uuid = () => "xxxxxxxx-xxxx-4xxx-8xxx-xxxxxxxxxxxx".replace(/x/g, () => Math.floor(Math.random() * 16).toString(16));
const cart = "http://cart-order:8000/v1";

function login(n) {
  const r = http.post(`${__ENV.OIDC_ISSUER}/protocol/openid-connect/token`, {
    grant_type: "password", client_id: "simulator", client_secret: __ENV.SIMULATOR_CLIENT_SECRET,
    username: `sim-${String(n).padStart(4, "0")}`, password: __ENV.SIMULATOR_USER_PASSWORD });
  if (r.status !== 200) throw new Error(`đăng nhập lỗi ${r.status}`);
  return r.json("access_token");
}

export function setup() {
  const tokens = Array.from({ length: HOT ? 50 : 100 }, (_, i) => login(i + 1));
  if (HOT) {
    for (const t of tokens) {
      for (const line of http.get(`${cart}/carts/me`, { headers: json(t) }).json("items"))
        http.del(`${cart}/carts/me/items/${line.variant_id}`, null, { headers: json(t) });
      http.post(`${cart}/carts/me/items`, JSON.stringify({ variant_id: HOT, quantity: 1 }), { headers: json(t) });
    }
    return { tokens };
  }
  const products = [];
  for (let i = 0; i < productIds.length; i += 50)
    products.push(...http.get(`http://catalog:8000/v1/products?ids=${productIds.slice(i, i + 50).join(",")}`).json("items")
      .map((p) => ({ id: p.id, variant: p.default_variant_id, query: p.title.split(/[^A-Za-z]+/).filter((w) => w.length > 2).slice(1, 4).join(" ") }))
      .filter((p) => p.query));
  return { tokens, products };
}

const at = (list, n) => list[n % list.length];

export function search({ products }) {
  // Mỗi lượt một sản phẩm khác nhau: đo đường xếp hạng, không đo cache. Không gửi X-Visitor-Id để không lọt vào A/B
  http.get(`http://search:8000/v1/search?q=${encodeURIComponent(at(products, execution.scenario.iterationInTest).query)}`,
    { headers: { "X-Session-Id": `sim-load-${__VU}` }, tags: { name: "search" } });
}

export function reco({ tokens }) {
  http.post("http://recommendation:8000/v1/recommendations", JSON.stringify({ slot: "home.for_you", top_k: 12 }),
    { headers: json(at(tokens, __ITER * 7 + __VU)), tags: { name: "reco" } });
}

export function page({ products }) {
  http.get(`http://storefront:3000/p/${at(products, __ITER * 101 + __VU * 13).id}`, { tags: { name: "page" } });
}

function placeOrder(token) {
  let current = http.get(`${cart}/carts/me`, { headers: json(token) }).json();
  for (const line of current.items.filter((l) => l.available < l.quantity)) // khách bỏ món vừa hết rồi đặt tiếp
    current = http.del(`${cart}/carts/me/items/${line.variant_id}`, null, { headers: json(token) }).json();
  if (!current.items.length) return null;
  return http.post(`${cart}/checkout`, JSON.stringify({ payment_method: "cod", expected_total_cents: current.total_cents,
    address: { full_name: "Khách mô phỏng", phone: "0900000000", line: "1 Đường Thử Nghiệm", province: "Hà Nội" } }),
    { headers: json(token, { "Idempotency-Key": uuid(), "X-Session-Id": `sim-load-${__VU}` }), tags: { name: "checkout" } });
}

export function buy({ tokens, products }) {
  const n = __ITER * 101 + __VU * 13;
  const token = at(tokens, n);
  const added = http.post(`${cart}/carts/me/items`, JSON.stringify({ variant_id: at(products, n).variant, quantity: 1 }), { headers: json(token) });
  if (added.status >= 400) return; // hết hàng: không tính vào SLO checkout
  const r = placeOrder(token);
  if (!r || [409, 429].includes(r.status)) return; // hết hàng, giá đổi, quá nhiều đơn mở: từ chối có chủ đích
  checkoutMs.add(r.timings.duration);
  checkoutOk.add(r.status === 201);
  if (r.status === 201) orders.add(1);
}

export function hot({ tokens }) {
  const r = placeOrder(tokens[__VU - 1]) || { status: 409 }; // món đã hết ngay lúc xem giỏ
  if (r.status === 201) orders.add(1);
  else if (r.status === 409) soldOut.add(1);
  check(r, { "201 hoặc 409": () => [201, 409].includes(r.status) });
}
