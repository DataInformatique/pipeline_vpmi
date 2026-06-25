# diag_odoo_acces.py
# ─────────────────────────────────────────────────────────────
# Diagnostic : compare les sociétés LISIBLES par l'utilisateur d'API
# avec ses sociétés réellement AUTORISÉES (res.users.company_ids).
# Sert à confirmer la cause du Fault 4 "Access to unauthorized companies".
# ─────────────────────────────────────────────────────────────

import xmlrpc.client

from config.settings import ODOO_URL, ODOO_DB, ODOO_USER, ODOO_PASSWORD

DROM_CIBLES = {"VPMI GUADELOUPE", "VPMI MARTINIQUE", "VPMI GUYANE",
               "VANDROMME PROMOTION MEDICAL INTERNATIONAL"}


def main():
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
    uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_PASSWORD, {})
    if not uid:
        print("Authentification ECHOUEE — verifier .env")
        return
    models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")
    print(f"Connecte — UID {uid} — user '{ODOO_USER}'\n")

    # 1) Toutes les societes que l'utilisateur peut LIRE
    lisibles = models.execute_kw(
        ODOO_DB, uid, ODOO_PASSWORD,
        "res.company", "search_read", [[]], {"fields": ["id", "name"]}
    )
    ids_lisibles = {c["id"]: c["name"] for c in lisibles}

    # 2) Societes reellement AUTORISEES pour l'utilisateur (company_ids)
    user = models.execute_kw(
        ODOO_DB, uid, ODOO_PASSWORD,
        "res.users", "read", [[uid]],
        {"fields": ["name", "login", "company_id", "company_ids"]}
    )[0]
    ids_autorises = set(user["company_ids"])

    print(f"Utilisateur : {user['name']} ({user['login']})")
    print(f"Societe principale : {user['company_id']}")
    print(f"\nSocietes LISIBLES ({len(ids_lisibles)}) :")
    for cid, nom in sorted(ids_lisibles.items()):
        autorise = "AUTORISEE" if cid in ids_autorises else "--- NON autorisee ---"
        cible = "  <== CIBLE PIPELINE" if nom in DROM_CIBLES else ""
        print(f"  id={cid:<3} {nom:<48} [{autorise}]{cible}")

    print(f"\nSocietes AUTORISEES (company_ids) : {sorted(ids_autorises)}")

    # 3) Verdict sur les cibles du pipeline
    manquantes = [
        (cid, nom) for cid, nom in ids_lisibles.items()
        if nom in DROM_CIBLES and cid not in ids_autorises
    ]
    print("\n" + "=" * 60)
    if manquantes:
        print("DIAGNOSTIC CONFIRME : sociétés cibles NON autorisees ->")
        for cid, nom in manquantes:
            print(f"  - id={cid} {nom}")
        print("\n=> Ajouter ces societes dans 'Societes autorisees' de l'utilisateur d'API dans Odoo.")
    else:
        print("Toutes les societes cibles sont autorisees. La cause du Fault 4 est ailleurs.")
    print("=" * 60)


if __name__ == "__main__":
    main()
