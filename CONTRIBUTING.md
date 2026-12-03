# Katkı Anayasası (Contributing)

Bu depo; toplantılara, bürokratik hiyerarşiye ve yapay İK süreçlerine değil, çalışan koda ve kriptografik iş kanıtına (Proof-of-Work) inanan **Otonom Sistem Mimarları** içindir.

## İlkeler

1. **Kod Konuşur, CV Değil**: Her değişiklik ölçülebilir, test edilebilir ve kendi başına doğrulanabilir olmalıdır.
2. **Sıfır Bağımlılık Şişkinliği**: Çekirdek protokoller sade, taşınabilir ve denetlenebilir tutulur (`cryptography` haricinde gereksiz ağır bağımlılıklar eklenmez).
3. **Oyun Teorisi ve Güvenlik**: P2P ve akıllı kontrat katmanlarındaki her değişiklik imzalı doğrulama, slashing değişmezleri (toplam fonların korunumu) ve reentrancy güvenliğini korumalıdır.

## Yerel Geliştirme ve Doğrulama

```bash
pip install -e ".[dev]"
pytest -v
python sovereign_cli.py demo
```

C++20 çekirdek havuzu için (Linux/macOS veya MSVC/CMake ortamında):

```bash
cmake -S orchestration/native -B build
cmake --build build
ctest --test-dir build --output-on-failure
```

Pull Request açmadan önce tüm testlerin eksiksiz geçtiğinden emin olun.
