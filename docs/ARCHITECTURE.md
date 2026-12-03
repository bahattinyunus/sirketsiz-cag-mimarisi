# Teknik Mimari Dokümanı — Şirketsiz Çağ Mimarisi

Bu belge, `sirketsiz-cag-mimarisi` deposundaki dört çekirdek katmanın matematiksel temellerini, protokol akışlarını ve sistem sınırlarını açıklar.

---

## 1. Üst Düzey Sistem Topolojisi

```mermaid
flowchart TB
    subgraph Node["Otonom Birey Düğümü (Sovereign Node)"]
        ID["Ed25519 Kimlik & DID"]
        DW["Deep Work Shield"]
        DISP["AgentDispatcher (Priority Pool)"]
        EDGE["Edge-AI Köprüsü (Ollama / OpenAI / Heuristic)"]
        EBPF["eBPF Ringbuf & Self-Healing Loop"]
        CPP["C++20 AgentThreadPool (std::jthread)"]

        DW --> DISP
        DISP --> EDGE
        DISP -.-> CPP
        EBPF -- "Hata / OOM / CUDA Trap" --> DISP
    end

    subgraph P2P["Swarm Protocols (Asyncio TCP P2P Mesh)"]
        HC["Ed25519 Challenge-Response Handshake"]
        TC["Tribe Call & Hardware/Skill Matcher"]
        LIFE["PopUpTribe Durum Makinesi"]
    end

    subgraph Trust["Post-HR Trust Graph"]
        POW["Hashcash Proof-of-Work"]
        LEDGER["Hash-Chained Attestation Ledger"]
        EIGEN["EigenTrust Motoru (a=0.20)"]
        GAME["Freerider & Sybil Dedektörü"]
    end

    subgraph Chain["Zero-Trust Settlement"]
        SOL["contracts/pop_up_tribe.sol"]
    end

    Node <--> HC
    HC --> TC --> LIFE
    LIFE --> SOL
    LIFE -- "Çözülme Onayları" --> LEDGER
    POW --> LEDGER --> EIGEN --> GAME --> TC
```

---

## 2. Bilişsel Orkestrasyon & eBPF Self-Healing Mimarisi

- **`DeepWorkShield`**: `is_sync_noise=True` veya düşük öncelikli (`LOW`, `BACKGROUND`) görevleri çalışan ajan iş parçacıklarını kesmeden asenkron bir kuyruğa (`diverted_tasks`) ayırır. `CRITICAL` görevler kalkanı doğrudan aşar.
- **`AgentDispatcher`**: `TaskPriority` (`CRITICAL=0` .. `BACKGROUND=4`) sıralı öncelik kuyruğu ile uzmanlık alanına (`cuda`, `ebpf`, `security`, `general`) göre sağlıklı işçiye görev atar ve `ContextPacket` token bütçesini koruyarak prompt derler.
- **Native C++20 & eBPF (`orchestration/native/`)**:
  - `agent_pool.hpp`: `std::jthread` + `std::stop_token` + `std::priority_queue` kullanan yüksek verimli C++20 iş parçacığı havuzu.
  - `ebpf_watchdog.bpf.c`: Linux çekirdeğindeki `sched:sched_process_exit` ve `oom:mark_victim` izleme noktalarından yakalanan olayları `BPF_MAP_TYPE_RINGBUF` üzerinden kullanıcı uzayındaki `SelfHealingLoop` bileşenine aktarır.
  - `SelfHealingLoop`: Üstel geri çekilme (exponential backoff) ile çöken ajanı yeniden başlatır; `max_restarts` eşiğini aşan kronik arızalı düğümleri `QUARANTINED` durumuna alır.

---

## 3. P2P Kabile Çağrısı ve Yaşam Döngüsü

```mermaid
sequenceDiagram
    participant A as Başlatıcı Düğüm (Mimar)
    participant B as Uzman Düğüm (Jetson/eBPF)
    participant SC as PopUpTribe Escrow

    A->>B: TCP HELLO (NodeProfile + client_nonce)
    B-->>A: CHALLENGE (server_nonce + Ed25519 sig)
    A->>B: AUTH (sig(server_nonce))
    B-->>A: WELCOME (Karşılıklı Kimlik Doğrulandı)
    A->>B: TRIBE_CALL (Yetenek, Donanım, Min Trust, Ödül, Teminat)
    B-->>A: TRIBE_BID (İmzalı Teklif + Teminat Taahhüdü)
    Note over A: TribeMatcher + TrustGraph Freerider/Sybil Filtresi
    A->>SC: createTribe + stakeAndJoin (BPS toplamı = 10.000)
    A->>B: TASK_EXEC (İmzalı Görev)
    B-->>A: TASK_RESULT (Çıktı + SHA-256 Deliverable Hash)
    A->>SC: settleAndDissolve() -> Ödeme + Slashing + Dağılma
    A->>B: TRIBE_DISSOLVE + Karşılıklı PeerAttestation -> Ledger
```

---

## 4. Post-HR Güven Ağı (EigenTrust + Oyun Teorisi)

1. **Kriptografik İş Kanıtı (`WorkProof`)**: Düğümlerin gerçek çıktıları (`git_commit`, `crisis_resolution`, `tribe_delivery`, `security_audit`) SHA-256 hashcash nonce ve Ed25519 imzası ile mühürlenir; zaman içinde yarılanma ömrü (`pow_half_life_days = 180`) ile ağırlıklandırılır.
2. **EigenTrust İterasyonu**:
   $$t^{(k+1)} = (1 - \alpha) C^T t^{(k)} + \alpha p, \quad \alpha = 0.20$$
   Burada ön-güven vektörü $p$, yalnızca doğrulanmış `WorkProof` skorlarından türetilir; böylece dışsal iş kanıtı olmayan sahte (Sybil) kümelerin kendi aralarındaki karşılıklı övgüyle itibar şişirmesi engellenir.
3. **Nash Dengesi Caydırıcı Teminat (`compute_nash_deterrent_stake`)**:
   Bir düğümün işten kaytarma (defection) yerine işbirliği (cooperation) stratejisini baskın strateji haline getirmesi için gereken minimum teminat $S$:
   $$S > \frac{c_{\text{efor}}}{p_{\text{tespit}}}$$
   Teminat bu eşiğin üzerinde kilitlendiğinde, parazit davranışın beklenen getirisi negatif olur ve rasyonel aktörler için dürüst teslimat tek denge noktası haline gelir.

---

## 5. Akıllı Kontrat (`contracts/pop_up_tribe.sol`)

`PopUpTribeEscrow` kontratı harici bağımlılık içermez (`^0.8.24`), `nonReentrant` kilidi ve **Checks-Effects-Interactions (CEI)** pull-payment (`withdraw()`) deseni uygular. İhanet eden (deliverable teslim etmeyen veya çoğunluk tarafından `flagDefector` ile işaretlenen) üyelerin teminatları (`slashedTotal`) dürüst üyeler arasında `shareBps` oranında paylaştırılır ve kabile `Dissolved` durumuna geçer.

---

## 6. V1.0-Alpha Genişletmeleri

- **Şifreli Anahtar Deposu & Kalıcı Kasa (`trust_graph/storage.py`)**: `EncryptedKeystore`, Ed25519 özel anahtarını `PBKDF2HMAC(SHA256, 200_000 iterations)` + `AES-256-GCM` ile diske yazar; `SovereignVault` ise `AttestationLedger` zincirini SQLite üzerinde tutar ve her yüklemede tüm kriptografik hash zincirini yeniden doğrular.
- **Git Commit İş Kanıtı Madencisi (`trust_graph/git_miner.py`)**: Yerel Git geçmişindeki gerçek commit diff istatistiklerinden (`files_changed`, `insertions`, `deletions`) karmaşıklık ağırlığı türeterek Ed25519 imzalı `WorkProof` kayıtları üretir.
- **X25519 Şifreli Kanal & Geçişli Gossip (`swarm_protocols/crypto_channel.py`, `gossip.py`)**: Ephemeral X25519 + HKDF-SHA256 oturum anahtarı ve AES-256-GCM zarf şifreleme; `P2PNode.gossip_discover()` ile yalnızca bir tohum (seed) düğüm üzerinden tüm ağdaki imzalı eş tablolarını doğrulayıp bağlantı kurma.
- **Web Komuta Merkezi (`dashboard/`)**: Python standart kütüphanesi (`ThreadingHTTPServer`) üzerinde koşan sıfır bağımlılıklı canlı kontrol paneli (`GET /api/overview`, `GET /api/trust`, `POST /api/shield`, `POST /api/dispatch`, `POST /api/fault`, `POST /api/tribe/simulate`).
