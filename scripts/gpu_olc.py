"""CPU ve CUDA'yı ExfilGraph ölçeğinde bir zamansal GNN eğitim adımıyla karşılaştırır."""
import time

import torch
from torch import nn
from torch_geometric.nn import GATv2Conv

SEQ, EDGE_DIM, HIDDEN = 12, 50, 64


class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = GATv2Conv(14, HIDDEN, edge_dim=EDGE_DIM, add_self_loops=False)
        self.gru = nn.GRUCell(HIDDEN, HIDDEN)
        self.head = nn.Linear(2 * HIDDEN + EDGE_DIM, 1)

    def forward(self, xs, edges, attrs):
        h, out = xs.new_zeros(xs.shape[1], HIDDEN), []
        for x, e, a in zip(xs, edges, attrs):
            h = self.gru(self.conv(x, e, a).relu(), h)
            out.append(self.head(torch.cat([h[e[0]], h[e[1]], a], 1)))
        return torch.cat(out)


def measure(device: str, nodes: int, n_edges: int, steps: int = 15) -> str:
    torch.manual_seed(0)
    xs = torch.randn(SEQ, nodes, 14, device=device)
    edges = torch.randint(0, nodes, (SEQ, 2, n_edges), device=device)
    attrs = torch.randn(SEQ, n_edges, EDGE_DIM, device=device)
    model = Model().to(device)
    opt = torch.optim.Adam(model.parameters())
    for step in range(steps + 3):
        if step == 3:  # ısınma adımları ölçüme girmez
            if device == "cuda":
                torch.cuda.synchronize()
            start = time.perf_counter()
        opt.zero_grad()
        loss = nn.functional.binary_cross_entropy_with_logits(
            model(xs, edges, attrs), torch.zeros(SEQ * n_edges, 1, device=device))
        loss.backward()
        opt.step()
    if device == "cuda":
        torch.cuda.synchronize()
    ms = (time.perf_counter() - start) / steps * 1000
    vram = f", en çok {torch.cuda.max_memory_allocated() / 2**20:.0f} MiB VRAM" if device == "cuda" else ""
    return f"{ms:.1f} ms/adım{vram}"


if __name__ == "__main__":
    print("torch", torch.__version__, "| cuda derlemesi", torch.version.cuda, "| kullanılabilir", torch.cuda.is_available())
    if torch.cuda.is_available():
        print(torch.cuda.get_device_name(), torch.cuda.get_device_capability(), "| desteklenen", torch.cuda.get_arch_list())
    for nodes, n_edges in ((35, 70), (320, 640), (2000, 8000), (4000, 32000)):
        for device in ("cpu", "cuda"):
            try:
                result = measure(device, nodes, n_edges)
            except Exception as err:  # ölçümün amacı hatayı raporlamak
                result = f"HATA {type(err).__name__}: {str(err).splitlines()[0][:160]}"
            print(f"{nodes:5} düğüm {n_edges:6} kenar x{SEQ} pencere  {device:4}  {result}", flush=True)
