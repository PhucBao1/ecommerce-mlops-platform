"""Two-tower, tháp người dùng là **lịch sử sản phẩm** thay cho embedding theo ID người dùng.

Khách trên sàn không có trong dữ liệu Amazon, nên embedding theo ID không bao giờ dùng được cho họ.
Ở đây ai có ít nhất một sản phẩm trong lịch sử đều có vector, không phải train lại.
"""

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from recsys.history.data import HISTORY, Items


class HistoryTwoTower(nn.Module):
    def __init__(self, items: Items, dim: int = 64, dropout: float = 0.1):
        super().__init__()
        self.register_buffer("text", torch.from_numpy(items.text), persistent=False)
        self.register_buffer("leaf", torch.from_numpy(items.leaf), persistent=False)
        self.item_id = nn.Embedding(items.n, dim)
        self.leaf_embedding = nn.Embedding(int(items.leaf.max()) + 1, dim)
        nn.init.normal_(self.item_id.weight, std=0.02)
        nn.init.normal_(self.leaf_embedding.weight, std=0.02)
        self.text_layer = nn.Linear(items.text.shape[1], dim)
        self.item_mlp = nn.Sequential(nn.Linear(dim, 2 * dim), nn.ReLU(), nn.Dropout(dropout), nn.Linear(2 * dim, dim))
        # Độ phổ biến gần đây đưa vào như một số cho trước: model chỉ còn phải học phần cá nhân hóa
        self.trend_weight = nn.Parameter(torch.tensor(1.0))
        self.recency = nn.Parameter(torch.linspace(0.5, -0.5, HISTORY))
        self.user_mlp = nn.Sequential(nn.Linear(dim, 2 * dim), nn.ReLU(), nn.Linear(2 * dim, dim))
        self.scale = nn.Parameter(torch.tensor(2.5))

    def item_vectors(self) -> torch.Tensor:
        x = self.item_id.weight + self.leaf_embedding(self.leaf) + self.text_layer(self.text)
        return F.normalize(x + self.item_mlp(x), dim=1)

    def user_vectors(self, items: torch.Tensor, history: torch.Tensor) -> torch.Tensor:
        """`history`: chỉ số sản phẩm, gần nhất trước, -1 là trống."""
        mask = history >= 0
        weight = torch.softmax(self.recency.expand(len(history), -1).masked_fill(~mask, -1e9), dim=1)
        pooled = (items[history.clamp(min=0)] * weight[..., None]).sum(1)
        return F.normalize(pooled + self.user_mlp(pooled), dim=1)

    def forward(self, history: torch.Tensor, trend: torch.Tensor) -> torch.Tensor:
        """`trend`: log độ phổ biến trước thời điểm của mẫu, [batch, số sản phẩm]."""
        items = self.item_vectors()
        return self.user_vectors(items, history) @ items.T * self.scale.exp() + self.trend_weight * trend

    @torch.no_grad()
    def export(self, trend: np.ndarray) -> dict[str, np.ndarray]:
        """Đủ để service tính điểm bằng NumPy, không cần PyTorch."""
        self.eval()
        first, _, last = self.user_mlp
        weight = self.trend_weight / self.scale.exp()
        arrays = {"item_vectors": self.item_vectors(), "popularity": weight * torch.from_numpy(trend), "popularity_weight": weight,
                  "recency": self.recency, "w1": first.weight, "b1": first.bias, "w2": last.weight, "b2": last.bias}
        return {k: v.detach().numpy().astype(np.float32) for k, v in arrays.items()}


def score(arrays: dict[str, np.ndarray], history: np.ndarray) -> np.ndarray:
    """Bản NumPy của `forward` (chia cho scale). Service `recommendation` có cùng công thức."""
    mask = history >= 0
    weight = np.where(mask, np.exp(arrays["recency"]), 0)
    weight = weight / np.maximum(weight.sum(1, keepdims=True), 1e-9)
    pooled = (arrays["item_vectors"][np.maximum(history, 0)] * weight[..., None]).sum(1)
    hidden = np.maximum(pooled @ arrays["w1"].T + arrays["b1"], 0)
    user = pooled + hidden @ arrays["w2"].T + arrays["b2"]
    user /= np.maximum(np.linalg.norm(user, axis=1, keepdims=True), 1e-9)
    return user @ arrays["item_vectors"].T + arrays["popularity"]
