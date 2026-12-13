# Şirketsiz Çağ Mimarisi (Company-less Age Architecture)

> **"Yarı Göçebe, Tam Seyyah Bir İşbirliği Ağı ve Sistem Orkestrasyonu Manifestosu"**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](pyproject.toml)
[![C++20](https://img.shields.io/badge/C%2B%2B-20%20jthread-00599C.svg)](orchestration/native/agent_pool.hpp)
[![eBPF](https://img.shields.io/badge/Linux-eBPF%20CO--RE-orange.svg)](orchestration/native/ebpf_watchdog.bpf.c)
[![Solidity 0.8.24](https://img.shields.io/badge/Solidity-0.8.24-363636.svg)](contracts/pop_up_tribe.sol)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

![Şirketsiz Çağ Mimarisi Hero Banner](docs/assets/hero_banner.svg)

> *"Kitle, her zaman bireysel otonominin ve zihinsel bütünlüğün mezarı olmuştur. Gerçek uyanış, sürünün psikozundan kopup kendi merkezini inşa etmekle başlar."* — **Carl G. Jung**
>
> *"Fabrikalar, okullar, kışlalar ve hastaneler birbirine benzer; çünkü hepsi aynı hiyerarşik itaat ve gözetim mekanizmasıyla tasarlanmıştır."* — **Michel Foucault**
>
> *"Su engellere göre şekil alır. Ordunun kalıcı bir formu olmamalıdır; tıpkı suyun sabit bir şekli olmadığı gibi. Düşmanın ve pazarın değişimine göre dönüşebilen kişi, ilahi bir mimardır."* — **Sun Tzu**
>
> *"Bölüşerek tok oluruz, bölünerek yok oluruz."* — **Yunus Emre**

---

## 1. Milat: Şirketlerin Çöküşü ve Fıtrata Dönüş

İnsan fıtratı; on bin kişilik yapay departmanlarda kaybolmak, mikromenajman ile yönetilmek, anlamsız İK metrikleriyle ölçülmek veya sabah 09.00 akşam 18.00 aralığında bir ofise (veya Zoom ekranına) zincirlenmek için evrimleşmemiştir. İnsan doğası, ortak bir ölüm-kalım amacı için bir araya gelen, birbirine derinden güvenen küçük kabilelere (**pop-up tribes**) yatkındır.

Tıpkı komünizmin insanın mülkiyet ve rekabet doğasına aykırı olduğu için kendi ağırlığı altında çökmesi gibi, bugünün devasa ve hiyerarşik şirket (**Corporate**) yapıları da *"otonomi, anlam arayışı ve bağımsızlık"* fıtratına ters düştüğü için çökmeye mahkumdur.

Bu repo, sıradan bir yazılım projesi değil; hiyerarşinin sonunu ve **Otonom Birey Düğümlerinin (Sovereign Nodes)** doğuşunu simgeleyen teknik bir anayasadır. Yeni çağın alaylı sistem mimarı, artık bir şirketin çalışanı değil; kendi donanımını, otonom ajanlarını ve bilişsel süreçlerini tek başına yöneten **"Kendi Obasının Beyi"**dir.

---

## 2. Mimari Felsefe: Orkestra Şefi ve Ajan Kaldıracı

Geleneksel yazılım mühendisliği, kod yazan işçiler (**coder**) üretir. Şirketsiz Çağ Mimarisi ise kendi sistemlerini tasarlayan **"Orkestra Şefleri" (System Architects)** yetiştirir. Bu yapının üzerinde yükseldiği üç temel sütun vardır:

- **Mutlak İzolasyon ve Derin Çalışma (Deep Work):** Özellikle düşük seviyeli yazılım, sistem mimarisi veya karmaşık otonom sistemler gibi yoğun bilişsel efor gerektiren alanlarda insan zihni bölünmeyi reddeder. Bir düğüm (**Sovereign Node**), akış (**flow**) haline girebilmek için dışarıdan gelen gereksiz senkronizasyon gürültüsünü keser.
- **Ajan İşgücü (Agentic Leverage):** Şirketsiz çağda altımızda insan çalıştırmayız. Rutin, analitik, siber güvenlik taramaları ve operasyonel kodlama süreçleri; lokalde (**Edge**) koşan LLM'lere ve otonom süreçlere devredilir. İnsan sadece strateji çizen, inisiyatif alan ve felsefi kararları veren **"Mimar"** olarak kalır.
- **Yarı Göçebe, Tam Seyyah Ruhu:** Cihazlara veya sunucu odalarına bağımlı değiliz. Sadece bir dizüstü bilgisayar, C++20, eBPF ve bir Edge-AI donanımı (örn: Jetson Orin Nano) ile dünyayı gezerek tam teşekküllü bir şirket gibi operasyon yürütebiliriz.

```mermaid
flowchart LR
    Mimar["Otonom Mimar (Sovereign Node)"] --> Shield["Deep Work Shield"]
    Shield --> Orch["orchestration/ (Dispatcher + Edge-AI + eBPF Self-Healing)"]
    Mimar --> Mesh["swarm_protocols/ (Asyncio TCP P2P + Ed25519 Handshake)"]
    Mesh --> Tribe["Geçici Kabile (Pop-Up Tribe)"]
    Tribe --> Contract["contracts/pop_up_tribe.sol (Escrow + Slashing)"]
    Tribe --> Trust["trust_graph/ (Proof-of-Work + EigenTrust + Game Theory)"]
    Trust -. "Liyakat & Parazit Filtresi" .-> Mesh
```

---

## 3. Sistem Bileşenleri ve Modüller

Bu depo, otonom bireyin teknik altyapısını kuran modüllerden oluşur. Klasik bir organizasyon şemasının, yapay zeka ve donanım limitlerinde nasıl simüle edildiğini gösterir.

### 🧠 [`orchestration/`](orchestration/) — Bilişsel Orkestrasyon Katmanı

![Bilişsel Orkestrasyon ve eBPF Self-Healing](docs/assets/orchestration_layer.svg)

Bir sistem mimarının, kendi lokal ağındaki yapay zeka ajanlarını bir C++ thread havuzu yönetir gibi yönettiği çekirdek modüldür.
- **Ajan Dispatcher ([`dispatcher.py`](orchestration/dispatcher.py)):** Öncelik kuyruklu görev atama, `ContextPacket` token bütçeli bağlam enjeksiyonu ve kurumsal gürültüyü kesen `DeepWorkShield`.
- **Edge-AI Köprüsü ([`edge_bridge.py`](orchestration/edge_bridge.py)):** Yerel donanım algılama (CPU/RAM/CUDA/Jetson/eBPF) ile `Ollama`, OpenAI uyumlu yerel sunucular ve çevrimdışı Edge simülatörü adaptörleri.
- **Self-Healing Loop ([`self_healing.py`](orchestration/self_healing.py)) & eBPF Watchdog ([`ebpf_watchdog.bpf.c`](orchestration/native/ebpf_watchdog.bpf.c)):** CUDA veya ağ/çekirdek seviyesinde çöken otonom süreçleri (Agent Node) eBPF tabanlı ringbuf izleme yapısıyla tespit edip üstel geri çekilme ile yeniden başlatan (veya kronik arızada karantinaya alan) otonom iyileşme döngüsü.
- **C++20 Yerel Thread Havuzu ([`agent_pool.hpp`](orchestration/native/agent_pool.hpp)):** `std::jthread`, `std::stop_token` ve öncelik kuyruğu kullanan yüksek performanslı yerel çekirdek.

### ⛺ [`swarm_protocols/`](swarm_protocols/) — Geçici Otonom Kabileler (Pop-Up Tribes)

![Geçici Otonom Kabileler P2P Ağı](docs/assets/popup_tribes_mesh.svg)

Patron-işçi veya departman ilişkisi bitti. Büyük bir proje (örn: otonom robotik bir arayüz veya siber güvenlik altyapısı) geldiğinde, farklı uzmanlıklara sahip bağımsız düğümler (diğer sistem mimarları, donanımcılar) P2P (Peer-to-Peer) protokolleri üzerinden geçici bir kabile kurar.
- **Kabile Çağrısı (Tribe Call — [`tribe_call.py`](swarm_protocols/tribe_call.py)):** Ağ üzerinde *"Şu donanım profiline ve şu uzmanlığa sahip bir düğüm (Node) aranıyor"* imzalı P2P çağrısı ve itibar/donanım eşleştiricisi.
- **Gerçek TCP P2P Mesh & Gossip ([`p2p_mesh.py`](swarm_protocols/p2p_mesh.py), [`gossip.py`](swarm_protocols/gossip.py)):** `asyncio` TCP üzerinde uzunluk-önekli JSON çerçeveleme, karşılıklı **Ed25519 Challenge-Response** el sıkışması ve merkeziyetsiz geçişli `gossip_discover()` düğüm keşfi.
- **Uçtan Uca Şifreli Kanal ([`crypto_channel.py`](swarm_protocols/crypto_channel.py)):** Ephemeral **X25519** anahtar değişimi, HKDF-SHA256 ve **AES-256-GCM** kimlik doğrulamalı zarf şifreleme.
- **Sıfır-Güven İşbirliği ([`tribe_lifecycle.py`](swarm_protocols/tribe_lifecycle.py) & [`contracts/pop_up_tribe.sol`](contracts/pop_up_tribe.sol)):** Proje bitiminde kar paylaşımını (`10_000` BPS) ve teminat kesintisini (slashing) baştan kilitleyen oyun teorisi destekli akıllı kontrat. İş biter, kontrat çalışır, kabile dağılır. Herkes göçebe özgürlüğüne geri döner.

### ⚖️ [`trust_graph/`](trust_graph/) — Post-HR Güven Ağı

![Post-HR Güven Ağı ve Oyun Teorisi](docs/assets/trust_graph_merit.svg)

İnsan kaynakları departmanları, yalanlarla dolu CV'ler ve yapay performans mülakatları insan fıtratındaki *"gerçek itibar"* (liyakat) kavramını yok etti. Bu yapıda CV yoktur.
- **Kriptografik Kimlik & İş Kanıtı ([`identity.py`](trust_graph/identity.py), [`proof_of_work.py`](trust_graph/proof_of_work.py)):** Ed25519 egemen kimlik (`did:sovereign:...`), SHA-256 hashcash iş kanıtı ve kurcalamaya karşı korumalı zincirleme onay defteri (`AttestationLedger`).
- **Gerçek Git Commit PoW Madencisi ([`git_miner.py`](trust_graph/git_miner.py)):** Doğrudan yerel Git geçmişindeki gerçek commit'lerden ve diff büyüklüklerinden imzalı `WorkProof` üreten madenci.
- **Şifreli Anahtar Deposu & SQLite Kasa ([`storage.py`](trust_graph/storage.py)):** PBKDF2-HMAC-SHA256 + AES-256-GCM şifreli Ed25519 `EncryptedKeystore` ve bütünlük doğrulamalı SQLite `SovereignVault`.
- **EigenTrust İtibar Motoru ([`reputation.py`](trust_graph/reputation.py)):** Yalnızca doğrulanmış Proof-of-Work temelli ön-güvene dayanan iteratif EigenTrust algoritması.
- **Oyun Teorisi ([`game_theory.py`](trust_graph/game_theory.py)):** Sistem, ağdaki kötü niyetli, kaytarıcı (freerider) veya kapalı Sybil kümelerini matematiksel olarak dışlayacak ve Nash dengesinde dürüstlüğü baskın strateji yapacak teminat hesaplarıyla tasarlanmıştır.

### 🎛️ [`dashboard/`](dashboard/) — Canlı Web Komuta Merkezi (Sovereign Command Center)
Sıfır harici bağımlılıklı (`ThreadingHTTPServer` + tek sayfa arayüz) yerel kontrol paneli; canlı Trust Graph SVG görselleştirmesi, Deep Work Shield anahtarı, anlık görev atama, eBPF hata enjeksiyonu ve Pop-Up Tribe slashing simülasyonu sunar.

---

## 4. Hızlı Başlangıç (Quickstart)

### Kurulum

```bash
git clone https://github.com/bahattinyunus/sirketsiz-cag-mimarisi.git
cd sirketsiz-cag-mimarisi
pip install -e ".[dev]"
```

### Komut Satırı ve Canlı Simülasyonlar

```bash
# Tüm mimariyi (Trust Graph + Deep Work + eBPF Self-Healing + Canlı TCP P2P Kabile + Slashing) uçtan uca çalıştır:
python sovereign_cli.py demo

# Yerel düğüm donanımını ve Ed25519 egemen kimliğini incele:
python sovereign_cli.py node-info

# Post-HR Güven Ağı (Proof-of-Work + EigenTrust + Freerider/Sybil denetimi):
python sovereign_cli.py trust-audit

# Bilişsel Orkestrasyon & CUDA/eBPF Self-Healing döngüsü:
python sovereign_cli.py orchestrate

# Gerçek Git commit geçmişinden kriptografik Proof-of-Work üret:
python sovereign_cli.py mine-git --limit 5

# PBKDF2 + AES-256-GCM şifreli Ed25519 anahtar kasası oluştur:
python sovereign_cli.py vault-init --out node_key.json --passphrase "sifre"

# Canlı Web Komuta Merkezini (http://127.0.0.1:8765) başlat:
python sovereign_cli.py dashboard

# İstanbul + Berlin (Jetson Orin) + Tokyo (eBPF) yarı göçebe kabile simülasyonu:
python examples/nomad_tribe_simulation.py
```

### Testleri Çalıştırma

```bash
# Python birim ve entegrasyon testleri (canlı TCP P2P ve CLI E2E dahil)
pytest -v

# C++20 AgentThreadPool derleme ve testleri (CMake + C++20 derleyici ile)
cmake -S orchestration/native -B build
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

---

## 5. Depo Yapısı

| Modül / Dosya | Rol ve Kapsam |
|---|---|
| [`orchestration/`](orchestration/) | `AgentDispatcher`, `DeepWorkShield`, `EdgeLLMBackend`, `SelfHealingLoop` |
| [`orchestration/native/`](orchestration/native/) | C++20 `AgentThreadPool` (`std::jthread`) & Linux CO-RE `ebpf_watchdog.bpf.c` |
| [`swarm_protocols/`](swarm_protocols/) | `P2PNode` (Ed25519 TCP mesh + Gossip), `crypto_channel` (X25519+AES-GCM), `TribeCall`, `PopUpTribe` |
| [`trust_graph/`](trust_graph/) | `SovereignIdentity`, `git_miner`, `EncryptedKeystore`, `SovereignVault`, `EigenTrust`, `FreeriderDetector` |
| [`dashboard/`](dashboard/) | Sıfır bağımlılıklı Canlı Web Komuta Merkezi (`DashboardServer`, `MissionControlState`, `index.html`) |
| [`contracts/pop_up_tribe.sol`](contracts/pop_up_tribe.sol) | Solidity `^0.8.24` Sıfır-Güven Escrow, Slashing ve Otomatik Dağılma Kontratı |
| [`sovereign_cli.py`](sovereign_cli.py) | Birleşik `sovereign` CLI arayüzü (`demo`, `node-info`, `orchestrate`, `trust-audit`) |
| [`examples/nomad_tribe_simulation.py`](examples/nomad_tribe_simulation.py) | Çok lokasyonlu yarı göçebe kabile ve defector slashing senaryosu |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Detaylı mimari diyagramlar, Nash dengesi türetimi ve protokol spesifikasyonu |
| [`tests/`](tests/) | Trust Graph, Orchestration, Canlı TCP P2P Mesh, Kontrat ve E2E CLI testleri |

---

## 6. Gelecek Vizyonu (Roadmap)

- [x] **V0.1 — Çekirdek Orkestrasyon & Güven Ağı:** Ajan orkestrasyon betiklerinin (`Python` / `C++20` / `eBPF`), Edge-AI donanım köprüsünün ve Ed25519 + EigenTrust tabanlı Post-HR Güven Ağının ayağa kaldırılması.
- [x] **V0.5 — Swarm Protocol Beta:** Bağımsız düğümler arasında gerçek TCP P2P Ed25519 el sıkışması, Kabile Çağrısı eşleşmesi, uzaktan görev icrası ve oyun teorisi destekli slashing / escrow akıllı kontratı (`contracts/pop_up_tribe.sol`).
- [x] **V1.0-Alpha — Egemen Düğüm Altyapısı:** X25519+AES-256-GCM şifreli kanal, geçişli Gossip eş keşfi, gerçek Git PoW madencisi, şifreli Ed25519 kasa, SQLite kalıcı defter ve canlı Web Komuta Merkezi (`dashboard/`).
- [ ] **V1.0 — Merkeziyetsiz Şirketsiz Çağ Platformu:** İnternet ölçeğinde libp2p / QUIC keşif ağı ve zincir üstü L2 doğrulama köprüsü ile küresel dağıtık üretim ağı.

---

## 7. Katkı (Contribution)

Bu repo; toplantılara ve takım içi yapay uyum süreçlerine inanmayan, vizyonunu kendi inşa etmek isteyen ve dijital dünyada kendi kurallarıyla var olan **"Otonom Sistem Mimarları"** için başlatılmıştır. Katkı kuralları için [CONTRIBUTING.md](CONTRIBUTING.md) dosyasına göz atın.

Eğer hiyerarşik bir dişli olmak yerine, kendi obanın beyi olmak istiyorsan, kodlarını bu anayasaya uygun olarak ekle.

> *Sistemi anlayanlar, onu yıkanlar arasından çıkar.*

---

<!-- ARAT-DYNAMICS-BRAND -->
<div align="center">

<h3>Şirketsiz Çağ Mimarisi (Company-less Age Architecture) — SİSTEM TASARIMI</h3>

<p>
  <i>Disiplinler arası sistem düşüncesi ve ileri teknoloji odağında geliştirilen proje.</i>
</p>

<p>
  <a href="https://github.com/ARAT-DYNAMICS">
    <img src="https://img.shields.io/badge/ARAT_DYNAMICS-ENGINEERING-0B1F3A?style=for-the-badge" alt="Arat Dynamics Engineering" />
  </a>
  <a href="https://github.com/bahattinyunus/sirketsiz-cag-mimarisi#readme">
    <img src="https://img.shields.io/badge/PROJECT%20FOCUS-S%C4%B0STEM%20TASARIMI-C8102E?style=for-the-badge" alt="PROJECT FOCUS: SİSTEM TASARIMI" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/OPEN_SOURCE-ARAT_DYNAMICS-1E293B?style=for-the-badge" alt="Open source by Arat Dynamics" />
  </a>
</p>

<p>
  <strong>Building What Comes Next</strong><br/>
  <sub>Tasarım &amp; Mühendislik: <a href="https://github.com/ARAT-DYNAMICS"><strong>Arat Dynamics</strong></a> &nbsp;·&nbsp; <a href="https://github.com/bahattinyunus"><strong>Bahattin Yunus ÇETİN</strong></a></sub>
</p>

<p>
  <sub><a href="https://github.com/bahattinyunus/sirketsiz-cag-mimarisi#readme">↑ Başa Dön</a></sub>
</p>

</div>
<!-- /ARAT-DYNAMICS-BRAND -->
