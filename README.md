# TED 2022 CPV öneri uygulaması

Bir ihale ilanındaki kategoriye (CPV kodu) hangi ek kategorilerin önerileceğini dört yöntemle gösterir:
Apriori, ürün tabanlı işbirlikçi filtreleme, içerik tabanlı (TF-IDF) ve EASE^R.

- **Öneri al:** kategori seç, dört yöntemin ortak görüşünü ve ayrı listelerini gör. Öneri çıkmazsa nedeni yazar.
- **Sepetini kur:** aldığın kategorileri seç, sepeti tamamlayan 10 öneri gelsin (EASE^R ya da kullanıcı tabanlı İF).
- **Karşılaştır:** Ekim–Aralık 2022 ilanlarında isabet, kapsam, örtüşme ve eşik taramaları.
- **Nasıl çalışır:** yöntemlerin açıklaması.

## Çalıştırma

```
pip install -r requirements.txt
streamlit run app.py
```

`veri/` klasöründe ham veri değil, önceden hesaplanmış özet tablolar bulunur. Öneri mantığı `oneri.py` içindedir;
ölçümler de aynı dosya kullanılarak yapılmıştır. CENG468, Oğuzhan Güneş (23255025).

## Veri kaynağı

TED (Tenders Electronic Daily) 2022 ihale ilanları, Avrupa Birliği Yayın Ofisi. Buradaki tablolar bu açık veriden türetilmiştir.
