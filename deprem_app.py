import streamlit as st
from streamlit_folium import st_folium
import folium
import numpy as np
import pandas as pd
from math import log10, sqrt, pow

# --- SAYFA AYARLARI ---
st.set_page_config(layout="wide", page_title="Neova CAT Modelling Tool v1.0")

# --- HAFIZA ---
if 'lat_center' not in st.session_state:
    st.session_state.lat_center = 40.87
if 'lon_center' not in st.session_state:
    st.session_state.lon_center = 28.95

# --- 1. ZEMİN VE COĞRAFİ KONTEXT (Vs30 Proxy) ---
def get_geo_context(lat, lon):
    # İstanbul Jeoloji Haritası Simülasyonu
    if (40.95 < lat < 41.05) and (28.53 < lon < 28.78): return 200, "Zayıf (Gürpınar/Esenyurt)"
    elif (40.96 < lat < 41.00) and (28.78 < lon < 28.92): return 220, "Çok Zayıf (Avcılar/Sahil)"
    elif (41.00 < lat < 41.05) and (28.92 < lon < 28.98): return 300, "Orta (Fatih/Haliç)"
    elif (40.87 < lat < 40.93) and (29.08 < lon < 29.25): return 280, "Zayıf (Anadolu Dolgu)"
    elif lat > 41.09: return 850, "Kaya (Kuzey Hattı)"
    else: return 520, "Sıkı Zemin (Standart)"

# --- 2. HESAPLAMA MOTORU (Akkar & Bommer 2010) ---
def calculate_pga(mw, dist_km, vs30):
    b1, b2, c1, c2 = 0.04, 0.55, -0.02, -0.95 
    if mw > 7.5: c2 = -0.85 # Uzak mesafe düzeltmesi
    
    r = sqrt(dist_km**2 + 8.0**2)
    site_term = -0.45 * log10(vs30 / 760)
    
    log_pga = b1 + (b2 * (mw - 6.0)) + (c2 * log10(r)) + site_term
    pga_g = pow(10, log_pga)
    return min(pga_g, 3.0) # Clamp

# --- 3. USGS RENK VE ŞİDDET SKALASI ---
def get_intensity(pga):
    if pga < 0.05: return "#ffffff", "I-III (Hissedilmez)"
    elif pga < 0.10: return "#a3e635", "IV (Hafif)"
    elif pga < 0.20: return "#facc15", "V (Orta)"
    elif pga < 0.35: return "#f97316", "VI (Güçlü)"
    elif pga < 0.60: return "#ef4444", "VII (Çok Güçlü)"
    elif pga < 0.90: return "#b91c1c", "VIII (YIKICI)"
    elif pga < 1.30: return "#7f1d1d", "IX (ÇOK YIKICI)"
    else: return "#450a0a", "X+ (EKSTREM)"

# --- 4. SİMÜLASYON ---
def run_simulation(lat_c, lon_c, mw):
    data = []
    lat_steps = np.arange(lat_c - 0.35, lat_c + 0.35, 0.02)
    lon_steps = np.arange(lon_c - 0.55, lon_c + 0.55, 0.02)
    
    for lat in lat_steps:
        for lon in lon_steps:
            dist = sqrt(((lat-lat_c)*111)**2 + ((lon-lon_c)*85)**2)
            vs30, soil_txt = get_geo_context(lat, lon)
            pga = calculate_pga(mw, dist, vs30)
            
            if pga > 0.02:
                color, desc = get_intensity(pga)
                data.append({
                    "Enlem": lat,
                    "Boylam": lon,
                    "PGA (g)": round(pga, 3),
                    "Şiddet Sınıfı": desc,
                    "Zemin Tipi": soil_txt,
                    "Mesafe (km)": round(dist, 1),
                    "bounds": [[lat, lon], [lat+0.02, lon+0.02]],
                    "color": color
                })
    return data

# --- ARAYÜZ ---
st.title("🏢 Neova Sigorta - Deprem Senaryo ve Risk Analiz Modeli")
st.markdown("**Metodoloji:** Akkar & Bommer (2010) | **Standart:** USGS ShakeMap | **Çıktı:** Grid Bazlı Risk Analizi")

with st.sidebar:
    st.header("Senaryo Parametreleri")
    mw = st.number_input("Büyüklük (Mw)", 5.0, 9.5, 7.4, 0.1)
    st.divider()
    
    # Manuel Giriş
    def update_manual():
        st.session_state.lat_center = st.session_state.m_lat
        st.session_state.lon_center = st.session_state.m_lon
    st.number_input("Enlem", 40.0, 42.0, st.session_state.lat_center, key="m_lat", on_change=update_manual)
    st.number_input("Boylam", 28.0, 30.0, st.session_state.lon_center, key="m_lon", on_change=update_manual)
    
    st.divider()
    st.info("👆 Haritaya tıklayarak veya koordinat girerek senaryoyu başlatın.")

col1, col2 = st.columns([3, 1])

with col1:
    m = folium.Map(location=[st.session_state.lat_center, st.session_state.lon_center], zoom_start=10, tiles="CartoDB positron")
    
    # Referanslar
    folium.PolyLine([(40.73, 29.90), (40.87, 29.10), (40.80, 28.10)], color="black", weight=2, dash_array='5', tooltip="KAF").add_to(m)
    folium.Marker([st.session_state.lat_center, st.session_state.lon_center], icon=folium.Icon(color="red", icon="star")).add_to(m)
    
    output = st_folium(m, width=900, height=600, key="main_map")
    
    if output and output['last_clicked']:
        if output['last_clicked']['lat'] != st.session_state.lat_center:
            st.session_state.lat_center = output['last_clicked']['lat']
            st.session_state.lon_center = output['last_clicked']['lng']
            st.rerun()

with col2:
    st.subheader("📊 Analiz Raporu")
    results = run_simulation(st.session_state.lat_center, st.session_state.lon_center, mw)
    
    if results:
        df = pd.DataFrame(results)
        
        # 1. ÖZET METRİKLER
        max_pga = df['PGA (g)'].max()
        riskli_alan = len(df[df['PGA (g)'] > 0.3]) # 0.3g üstü riskli
        
        st.metric("Maksimum PGA", f"{max_pga} g")
        st.metric("Yüksek Riskli Grid Sayısı", f"{riskli_alan}")
        
        # 2. ÖNİZLEME HARİTASI
        res_map = folium.Map(location=[st.session_state.lat_center, st.session_state.lon_center], zoom_start=9, tiles="CartoDB positron")
        for box in results:
            folium.Rectangle(
                bounds=box['bounds'], color=None, fill=True, fill_color=box['color'], fill_opacity=0.6,
                tooltip=f"{box['Şiddet Sınıfı']} | PGA: {box['PGA (g)']}g"
            ).add_to(res_map)
        st_folium(res_map, width=300, height=250)
        
        # 3. İNDİRME BUTONU (CSV - Excel Formatında Açılır)
        st.write("---")
        st.write("📥 **Veri Dökümü:**")
        
        csv = df.drop(columns=['bounds', 'color']).to_csv(index=False).encode('utf-8')
        
        st.download_button(
            label="Sonuçları Excel (CSV) Olarak İndir",
            data=csv,
            file_name=f'deprem_senaryo_mw{mw}.csv',
            mime='text/csv',
        )
        
    else:
        st.warning("Veri yok.")