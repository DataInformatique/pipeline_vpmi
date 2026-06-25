# Comparaison fichier "ANALYSE COMPTABILITE VPMI.xlsx" vs sorties pipeline
# Accès colonnes par POSITION (les en-têtes Excel ont des accents mal encodés).
import pandas as pd, warnings
warnings.filterwarnings('ignore')

XL = 'data_sources/ANALYSE COMPTABILITE VPMI.xlsx'

# ── PRODUITS (ventes) : pos 4=Date, 16=Crédit, 17=Débit, 21=A-ZONE ──
pr = pd.read_excel(XL, sheet_name='PRODUITS')
pr.columns = [f'c{i}' for i in range(len(pr.columns))]
pr['CA'] = pd.to_numeric(pr['c16'], errors='coerce').fillna(0) - pd.to_numeric(pr['c17'], errors='coerce').fillna(0)
pr['Date'] = pd.to_datetime(pr['c4'], errors='coerce')
print('=== FICHIER PRODUITS (ventes) ===')
print('Lignes :', len(pr), '| periode :', pr['Date'].min().date(), '->', pr['Date'].max().date())
print('CA total (Credit-Debit) :', round(pr['CA'].sum(), 2))
print('CA par mois :')
print(pr.groupby([pr['Date'].dt.year, pr['Date'].dt.month])['CA'].sum().round(2).to_string())
print('CA par zone A (c21) :')
print(pr.groupby('c21')['CA'].sum().round(2).to_string())

# ── CHARGES : pos 0=Date, 6=Débit, 7=Crédit, 12=A-ZONE, 14=C ──
ch = pd.read_excel(XL, sheet_name='CHARGES')
ch.columns = [f'c{i}' for i in range(len(ch.columns))]
ch['M'] = pd.to_numeric(ch['c6'], errors='coerce').fillna(0) - pd.to_numeric(ch['c7'], errors='coerce').fillna(0)
ch['Date'] = pd.to_datetime(ch['c0'], errors='coerce')
print('\n=== FICHIER CHARGES ===')
print('Lignes :', len(ch), '| periode :', ch['Date'].min().date(), '->', ch['Date'].max().date())
print('Montant total (Debit-Credit) :', round(ch['M'].sum(), 2))
print('Total par zone A (c12) :')
print(ch.groupby('c12')['M'].sum().round(2).to_string())

# ── PIPELINE F_Ventes (periode commune) ──
DMAX = pr['Date'].max()
fv = pd.read_csv('output_data/F_Ventes.csv', sep=';', encoding='utf-8-sig')
fv['d'] = pd.to_datetime(fv['date_facturation'], errors='coerce')
m = (fv['d'] >= '2026-01-01') & (fv['d'] <= DMAX)
print('\n=== PIPELINE F_Ventes (2026-01-01 -> %s) ===' % DMAX.date())
print('Lignes :', int(m.sum()), '| CA (ca_net) :', round(fv.loc[m, 'ca_net'].sum(), 2))
print('CA par mois :')
print(fv[m].groupby(fv['d'].dt.month)['ca_net'].sum().round(2).to_string())

# ── PIPELINE F_Charges (periode commune) ──
fc = pd.read_csv('output_data/F_Charges.csv', sep=';', encoding='utf-8-sig')
fc['d'] = pd.to_datetime(fc['date_charge'], errors='coerce')
mc = (fc['d'] >= '2026-01-01') & (fc['d'] <= DMAX)
print('\n=== PIPELINE F_Charges (2026-01-01 -> %s) ===' % DMAX.date())
print('Lignes :', int(mc.sum()), '| Montant total :', round(fc.loc[mc, 'montant_charge'].sum(), 2))
print('Total par zone A (partie_a) :')
print(fc[mc].groupby(fc['partie_a'].fillna(''))['montant_charge'].sum().round(2).to_string())
