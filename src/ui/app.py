"""Client Streamlit : aucune logique d'autorisation ni d'optimisation côté interface."""
import json
import os
import csv
import io
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

st.set_page_config(page_title="OrdoPlan · Atelier", page_icon="◷", layout="wide")
API = os.getenv("API_URL", "http://127.0.0.1:8000")
ROOT = Path(__file__).resolve().parents[2]
st.markdown("""<style>
.stApp {background:#f4f6fa;color:#162439;}
.block-container {padding-top:2.4rem;max-width:1440px;}
h1,h2,h3 {color:#142238;letter-spacing:-.025em;}
[data-testid="stMetric"] {background:#fff;border:1px solid #dfe5ee;border-radius:14px;padding:18px;box-shadow:0 4px 16px #13263a08;}
[data-testid="stSidebar"] {background:#e8eef7;border-right:1px solid #d7e0ed;}
.hero {border-radius:18px;background:linear-gradient(110deg,#101d32,#203f61);color:#fff;padding:clamp(24px,4vw,48px);margin-bottom:20px;border-left:5px solid #56dbc5;}
.hero h1{color:#fff;margin:0;font-size:clamp(2rem,5vw,3.4rem);line-height:1.13;}
.hero p{color:#d6e6f7;margin:10px 0 0;font-size:1.08rem;}
[data-baseweb="tab-list"] {gap:.65rem;border-bottom:1px solid #d6dfeb;}
[data-baseweb="tab"] {padding:.75rem .5rem;font-weight:650;}
button[kind="primary"] {background:#104f64;border-color:#104f64;color:white;}
button[kind="primary"]:hover {background:#0a3b4b;border-color:#0a3b4b;color:white;}
</style>""", unsafe_allow_html=True)


def call(method, path, **kwargs):
    headers = {"Authorization": "Bearer "+st.session_state.get("token", "")}
    try:
        response = requests.request(method, API+path, headers=headers, timeout=65, **kwargs)
        if not response.ok:
            try:
                message = response.json().get("detail", response.text)
            except ValueError:
                message = response.text[:500]
            st.error(f"{response.status_code} · {message}")
            return None
        return response.json()
    except requests.RequestException:
        st.error("L'API n'est pas joignable. Lancez OrdoPlan avec le script de démarrage.")
        return None


def hhmm(minute):
    value = 480+int(minute)
    return f"{value//60%24:02d}:{value%60:02d}"+(f" J+{value//1440}" if value>=1440 else "")


def remember_plan(result):
    if not result:
        return
    st.session_state.result = result
    action = result.get("proposed_action")
    if action:
        draft_id = action["draft_id"]
        st.session_state.active_draft_id = draft_id
        st.session_state.baseline_id = draft_id
        draft = call("GET", "/drafts/"+draft_id)
        if draft:
            st.session_state.active_instance = draft["payload"]["instance"]


def gantt(schedule, instance=None, key="gantt-planning"):
    ops = schedule.get("operations", [])
    if not ops:
        return
    fig = go.Figure()
    colors = {"CNC-A": "#0f8b8d", "CNC-B": "#3970bb", "TOUR-C": "#976fc0"}
    for p in ops:
        if p["setup"]:
            fig.add_trace(go.Bar(y=[p["machine"]], x=[p["setup"]], base=[p["start"]-p["setup"]], orientation="h", marker_color="#c9d2de", name="Réglage", text=[""], showlegend=False, hovertemplate=f"Réglage {p['setup']} min<extra></extra>"))
        fig.add_trace(go.Bar(y=[p["machine"]], x=[p["end"]-p["start"]], base=[p["start"]], orientation="h", marker_color=colors.get(p["machine"], "#0f8b8d"), marker_line_color="white", marker_line_width=2, text=[p["order_id"]], textposition="inside", insidetextanchor="middle", name=p["order_id"], showlegend=False, hovertemplate=f"{p['order_id']} · {p['machine']}<br>{hhmm(p['start'])} → {hhmm(p['end'])}<br>Réglage {p['setup']} min<extra></extra>"))
    end = max(480, schedule.get("makespan", 480)+30)
    fig.update_layout(barmode="overlay", height=290, margin=dict(l=10,r=10,t=20,b=10), paper_bgcolor="white", plot_bgcolor="white", font_color="#294757", xaxis=dict(range=[0,end], tickmode="array", tickvals=list(range(0,end+1,60)), ticktext=[hhmm(t) for t in range(0,end+1,60)], gridcolor="#edf1f5", title="Journée fictive · réglages en gris"), yaxis=dict(autorange="reversed", title=""))
    if instance:
        for machine in instance.get("machines", []):
            for w in machine.get("unavailable", []):
                fig.add_vrect(x0=w["start"],x1=w["end"],fillcolor="#e55c5c",opacity=.12,line_width=0,annotation_text="Indisponibilité "+machine["id"],annotation_position="top left")
    st.plotly_chart(fig, width="stretch", key=key)


def show_answer(result, key_prefix="plan"):
    if not result:
        return
    st.markdown(result["answer"])
    if result.get("clarification_question"):
        st.info(result["clarification_question"])
    for uncertainty in result.get("uncertainties", []):
        st.caption("À confirmer : "+uncertainty)
    schedule = result.get("schedule")
    if schedule and schedule.get("operations"):
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Retard pondéré", f"{schedule['weighted_tardiness']} min")
        c2.metric("Fin de journée", hhmm(schedule["makespan"]))
        c3.metric("OF déplacés", result.get("diff", {}).get("moved_count", 0))
        c4.metric("Calcul", f"{schedule['elapsed_seconds']:.2f} s")
        gantt(schedule, st.session_state.get("active_instance"))
        frame = pd.DataFrame(schedule["operations"])
        display = frame.copy()
        for col in ["start", "end"]:
            display[col] = display[col].map(hhmm)
        st.dataframe(display.rename(columns={"order_id":"OF","machine":"Machine","start":"Début","end":"Fin","setup":"Réglage (min)"}), hide_index=True, width="stretch")
        a,b = st.columns(2)
        a.download_button("Exporter le planning CSV", frame.to_csv(index=False), "planning_ordoplan.csv", "text/csv")
        b.download_button("Exporter le résultat JSON", json.dumps(result, ensure_ascii=False, indent=2), "resultat_ordoplan.json", "application/json")
    citations = result.get("citations", [])
    if citations:
        with st.expander(f"Sources vérifiables · {len(citations)} références"):
            for c in citations:
                st.markdown(f"**{c['document_id']} · page {c['page']} · {c['element_id']} · v{c['version']}**")
                st.caption(c["excerpt"])
                if st.button("Ouvrir ce PDF", key=key_prefix+"-doc-"+c["document_id"]+str(c["page"])+c["element_id"]):
                    r = requests.get(f"{API}/documents/{c['document_id']}/{c['page']}", headers={"Authorization":"Bearer "+st.session_state.token}, timeout=15)
                    if r.ok:
                        st.download_button("Télécharger le PDF",r.content,c["document_id"]+".pdf", "application/pdf", key=key_prefix+"-download-"+c["document_id"]+c["element_id"])
    with st.expander("Trace et versions de l'exécution"):
        st.write(" → ".join(result.get("trace", [])))
        st.json(result.get("versions", {}))


with st.sidebar:
    st.markdown("## ◷ OrdoPlan")
    st.caption("L'atelier, dans le bon ordre.")
    if "token" not in st.session_state:
        with st.form("login"):
            username = st.text_input("Identifiant", "chef")
            password = st.text_input("Mot de passe", "OrdoPlan-demo-2026!", type="password")
            if st.form_submit_button("Se connecter", type="primary"):
                result = call("POST", "/auth/login", json={"username":username,"password":password})
                if result:
                    st.session_state.token = result["access_token"]
                    st.session_state.user = result["user"]
                    st.rerun()
        st.caption("Comptes de démonstration : chef, planif, lecture, chef2. Mot de passe commun prérempli.")
    else:
        user = st.session_state.user
        st.markdown(f"**{user['id']}** · {user['role']}")
        st.caption(user["workshop"])
        if st.button("Se déconnecter"):
            call("POST", "/auth/logout")
            st.session_state.clear(); st.rerun()
        st.divider()
        st.caption("Données entièrement fictives. Le solveur calcule ; les sources justifient ; le chef approuve.")
        health = call("GET", "/health")
        if health:
            st.caption(f"Lecture : {health['model_mode']} · recherche : {health['retrieval_mode']}")

st.markdown('<div class="hero"><h1>Pilotage de l’atelier</h1><p>OrdoPlan · Ordonnancement et validation des plannings MES</p></div>', unsafe_allow_html=True)
if "token" not in st.session_state:
    st.subheader("Votre journée de production, sous contrôle")
    st.write("Calculez un planning vérifié, comparez l'effet d'une panne ou d'une urgence et préparez sa publication dans le MES.")
    st.info("Connectez-vous dans le panneau de gauche pour ouvrir l'atelier fictif.")
    st.stop()

workshop = st.session_state.user["workshop"]
tabs = st.tabs(["Atelier & planning", "Assistant documentaire", "Documents & photos", "Validation MES", "Évaluation & guide"])

with tabs[0]:
    st.subheader("Une décision appuyée sur les contraintes")
    a,b = st.columns([1,1])
    with a:
        instance = st.selectbox("Instance d'atelier", ["demo"]+[f"instance-{i:02d}" for i in range(50)] if workshop == "ATELIER-1" else ["demo"])
    with b:
        st.caption("2 centres CNC · familles ALU / ACIER · 8 OF · outillage partagé")
        if st.session_state.get("import_id"):
            use_import = st.checkbox("Utiliser le dernier export ERP importé", value=True)
        else:
            use_import = False
    if st.button("Calculer le planning initial", type="primary", disabled=st.session_state.user["role"] == "lecteur"):
        with st.spinner("Lecture ERP via MCP, optimisation et contrôle indépendant…"):
            body = {"mode":"plan","workshop_id":workshop,"instance_id":instance,"question":"Planning initial selon les gammes, changements de série et outillage unique."}
            if use_import:
                body["import_id"] = st.session_state.import_id
            result = call("POST", "/assistant", json=body)
            remember_plan(result)
    if st.session_state.get("baseline_id"):
        with st.expander("Replanifier après un aléa", expanded=False):
            with st.form("event"):
                c1,c2,c3 = st.columns(3)
                kind = c1.selectbox("Aléa", ["Panne machine", "Commande urgente OF-109", "Retard matière"])
                minute = c2.number_input("Début · minutes depuis 08:00", min_value=0, max_value=720, value=150, step=5)
                duration = c3.number_input("Durée · minutes", min_value=1,max_value=720,value=180,step=5)
                machine = c1.selectbox("Machine concernée", ["CNC-B","CNC-A"])
                order = c2.text_input("OF pour retard matière", "OF-107")
                confirmed = st.checkbox("J'ai confirmé l'instant, la durée et la machine de l'aléa")
                if st.form_submit_button("Recalculer et comparer", disabled=st.session_state.user["role"] == "lecteur"):
                    if not confirmed:
                        st.info("Confirmez les champs de l'aléa avant le calcul.")
                    else:
                        event = {"kind":{"Panne machine":"breakdown","Commande urgente OF-109":"urgent","Retard matière":"material_delay"}[kind],"start":minute,"duration":duration,"machine_id":machine,"order_id":order}
                        with st.spinner("Replanification des opérations futures…"):
                            result = call("POST","/assistant",json={"mode":"plan","workshop_id":workshop,"baseline_draft_id":st.session_state.baseline_id,"event":event,"question":"Expliquer les écarts et les retards après aléa."})
                        remember_plan(result)
    show_answer(st.session_state.get("result"))

with tabs[1]:
    st.subheader("Une réponse, ses preuves")
    with st.form("question"):
        question = st.text_area("Question sur les gammes et les règles", "Quel est le temps de changement de série ALU vers ACIER ?")
        if st.form_submit_button("Rechercher dans mes documents", type="primary"):
            with st.spinner("Recherche hybride et vérification des références…"):
                st.session_state.document_answer = call("POST","/assistant",json={"workshop_id":workshop,"mode":"question","question":question})
    show_answer(st.session_state.get("document_answer"),key_prefix="document")

with tabs[2]:
    left,right = st.columns(2)
    with left:
        st.subheader("Lire un export ERP")
        erp = st.file_uploader("Carnet de commandes CSV ou Excel",type=["csv","xlsx"], key="erp")
        if st.button("Valider et importer l'export",disabled=not erp):
            result = call("POST","/imports/erp",files={"file":(erp.name,erp.getvalue())})
            if result:
                st.session_state.import_id = result["import_id"]
                st.success(f"{len(result['orders'])} OF validés. Export disponible dans l'onglet planning.")
                st.dataframe(pd.DataFrame(result["orders"])[["id","reference","quantity","due","release","priority"]],hide_index=True)
        st.subheader("Extraire un PDF")
        pdf = st.file_uploader("Ordre papier ou document PDF",type=["pdf"])
        if st.button("Extraire le contenu PDF",disabled=not pdf):
            result = call("POST","/imports/pdf",files={"file":(pdf.name,pdf.getvalue())})
            if result:
                st.json(result)
                orders = [item for item in result["observations"] if item["observation"]["kind"] == "work_order"]
                if len(orders) == 1:
                    item = orders[0]
                    st.session_state.image_result = {
                        "observation": item["observation"],
                        "ocr": result["pages"][item["page"]-1]["text"],
                        "uncertainties": [f"Champs extraits du PDF à vérifier, page {item['page']}."],
                        "clarification_question": "Confirmez les valeurs dans le formulaire de l’ordre.",
                    }
    with right:
        st.subheader("Lire une photographie")
        image = st.file_uploader("Afficheur ou ordre de fabrication",type=["png","jpg","jpeg","webp"])
        sample = st.selectbox("Ou choisir une image de démonstration",["—","afficheur_cnc_b.png","ordre_OF_109.png","illisible.png","injection.png"])
        if st.button("Analyser la photographie", type="primary",disabled=not image and sample=="—"):
            content = image.getvalue() if image else (ROOT/"data/sample_images"/sample).read_bytes()
            st.image(content,width=450)
            with st.spinner("Lecture locale et recherche de champs…"):
                st.session_state.image_result = call("POST","/analyze",files={"file":(image.name if image else sample,content)})
        if st.session_state.get("image_result"):
            if notice := st.session_state.pop("photo_plan_notice", None):
                st.info(notice)
            result = st.session_state.image_result
            observation = result["observation"]
            show_answer({
                **result,
                "answer": {
                    "machine_display": f"Afficheur candidat · **{observation.get('machine_id', '')}**",
                    "work_order": f"Ordre de fabrication candidat · **{observation.get('id', '')}**",
                }.get(observation["kind"], "Lecture incertaine"),
            }, key_prefix="photo")
            with st.expander("Lecture OCR et VLM"):
                st.json(observation)
                st.text(result["ocr"])
                vlm = result.get("vlm")
                if vlm:
                    labels = {
                        "machine_id": "machine", "state": "état", "alarm_code": "alarme",
                        "id": "numéro d’OF", "reference": "référence", "quantity": "quantité", "due": "échéance",
                    }
                    if matches := vlm.get("matching_fields"):
                        st.caption("Champs concordants entre OCR et VLM · " + ", ".join(labels.get(field, field) for field in matches))
                    st.text(vlm["text"])
            if observation["kind"] == "machine_display" and st.session_state.user["role"] != "lecteur":
                baseline = st.session_state.get("baseline_id")
                if not baseline:
                    st.info("Calculez le planning initial dans l’onglet Atelier & planning.")
                else:
                    machines = [m["id"] for m in st.session_state.get("active_instance", {}).get("machines", [])]
                    if machines:
                        with st.form("validated_photo_event"):
                            detected = observation.get("machine_id")
                            machine_id = st.selectbox("Machine à confirmer", machines, index=machines.index(detected) if detected in machines else None)
                            start = st.number_input("Début de l’arrêt · minutes après 08:00", min_value=0, max_value=720, value=None)
                            duration = st.number_input("Durée de l’arrêt · minutes", min_value=1, max_value=720, value=observation.get("downtime_minutes"))
                            confirmed = st.checkbox("Je confirme la machine, le début et la durée d’arrêt.")
                            if st.form_submit_button("Replanifier après l’arrêt", type="primary"):
                                if not confirmed or machine_id is None or start is None or duration is None:
                                    st.warning("Renseignez et confirmez les trois champs avant le calcul.")
                                else:
                                    event = {"kind":"breakdown", "machine_id":machine_id, "start":start, "duration":duration}
                                    plan = call("POST", "/assistant", json={"mode":"plan", "workshop_id":workshop, "baseline_draft_id":baseline, "event":event})
                                    if plan:
                                        remember_plan(plan)
                                        st.session_state.photo_plan_notice = "Résultat disponible dans Atelier & planning."
                                        st.rerun()
            if observation["kind"] == "work_order" and st.session_state.user["role"] != "lecteur":
                baseline = st.session_state.get("baseline_id")
                if not baseline:
                    st.info("Calculez le planning initial avant d’insérer cet OF.")
                else:
                    with st.form("validated_photo_order"):
                        order_id = st.text_input("Numéro d’OF", observation.get("id") or "")
                        reference = st.text_input("Référence article", observation.get("reference") or "")
                        read_quantity = observation.get("quantity")
                        read_due = observation.get("due")
                        quantity = st.number_input("Quantité", min_value=1, max_value=10000, value=read_quantity if read_quantity and 1 <= read_quantity <= 10000 else None)
                        due = st.number_input("Échéance · minutes après 08:00", min_value=1, max_value=10080, value=read_due if read_due and 1 <= read_due <= 10080 else None)
                        release = st.number_input("Arrivée de l’OF · minutes après 08:00", min_value=0, max_value=720, value=None)
                        priority = st.number_input("Priorité", min_value=1, max_value=10, value=None)
                        confirmed = st.checkbox("Je confirme les champs de cet ordre.")
                        if st.form_submit_button("Insérer l’OF et replanifier", type="primary"):
                            if not confirmed or not order_id or not reference or None in (quantity, due, release, priority):
                                st.warning("Renseignez et confirmez tous les champs de l’OF.")
                            else:
                                csv_file = io.StringIO()
                                writer = csv.writer(csv_file)
                                writer.writerow(["id", "reference", "quantity", "due", "release", "priority"])
                                writer.writerow([order_id, reference, quantity, due, release, priority])
                                uploaded = call("POST", "/imports/erp", files={"file": ("of-confirme.csv", csv_file.getvalue().encode())})
                                if uploaded:
                                    plan = call("POST", "/assistant", json={"mode":"plan", "workshop_id":workshop, "baseline_draft_id":baseline, "event":{"kind":"urgent","start":release}, "import_id":uploaded["import_id"]})
                                    if plan:
                                        remember_plan(plan)
                                        st.session_state.photo_plan_notice = "Résultat disponible dans Atelier & planning."
                                        st.rerun()

with tabs[3]:
    st.subheader("Le planning exact, puis votre accord")
    draft_id = st.text_input("Identifiant du brouillon",st.session_state.get("active_draft_id", ""))
    if draft_id:
        draft = call("GET","/drafts/"+draft_id)
        if draft:
            st.caption("Empreinte du contenu : "+draft["hash"])
            gantt(draft["payload"]["schedule"],draft["payload"]["instance"],key="gantt-validation")
            st.dataframe(pd.DataFrame(draft["payload"]["schedule"]["operations"]),hide_index=True)
            agreement = st.checkbox("J'ai vérifié ce planning exact et j'approuve sa publication dans le MES de démonstration")
            a,b,c = st.columns(3)
            if a.button("Approuver ce contenu",disabled=not agreement or st.session_state.user["role"] != "chef",type="primary"):
                approved = call("POST",f"/drafts/{draft_id}/approve",json={"hash":draft["hash"],"confirmed":True})
                if approved:
                    st.session_state.approval = {"draft_id":draft_id, "token":approved["approval_token"]}
                    st.success("Accord enregistré pour 5 minutes. La publication reste à déclencher.")
            approved = st.session_state.get("approval", {})
            if b.button("Publier dans le MES",disabled=approved.get("draft_id") != draft_id):
                published = call("POST",f"/drafts/{draft_id}/publish",json={"approval_token":approved["token"]})
                if published:
                    st.success(f"Planning publié · version MES {published['publication_id']}")
            if c.button("Annuler le brouillon"):
                result = call("POST",f"/drafts/{draft_id}/cancel")
                if result:
                    st.success("Brouillon annulé")
    st.divider()
    if st.button("Consulter l'historique MES"):
        st.session_state.history = call("GET","/publications")
    if st.session_state.get("history"):
        st.dataframe(pd.DataFrame(st.session_state.history),hide_index=True)
        pub_id = st.number_input("Version à restaurer",min_value=1,step=1)
        if st.button("Préparer un retour à cette version"):
            result = call("POST",f"/publications/{pub_id}/rollback-draft")
            if result:
                st.session_state.active_draft_id = result["id"]
                st.info("Nouveau brouillon : "+result["id"]+". Une nouvelle approbation est requise.")

with tabs[4]:
    st.subheader("Un prototype mesuré et reproductible")
    st.write("Le dépôt contient 40 documents fictifs, 50 instances, les données d'adaptation, les scénarios d'évaluation et les résultats observés. Les résultats CPU ne constituent pas un benchmark GPU ou industriel.")
    for name in ["evaluation.json","retrieval_metrics.json","neural_reranker_metrics.json"]:
        path = ROOT/"reports"/name
        if path.exists():
            with st.expander(name):
                st.json(json.loads(path.read_text()))
    st.markdown("**Parcours de démonstration** : planning initial → panne confirmée → urgence → comparaison → approbation → publication → ambiguïté → accès refusé.")
    st.caption("Si une panne chevauche une opération gelée, le modèle signale une impossibilité. Le chef doit alors préciser la suspension réelle de l'opération : le prototype ne l'invente pas.")
    if st.button("Créer un code d'association Telegram"):
        result = call("POST","/telegram/link-code")
        if result:
            st.code("/link "+result["code"])
            st.caption("À envoyer au bot configuré dans les 5 minutes.")
