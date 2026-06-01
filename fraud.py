import networkx as nx
import random
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from neo4j import GraphDatabase

LABELS = ["Consommateur", "Dealer", "Fournisseur"]
COLORS = {"Consommateur": "#4A90D9", "Dealer": "#E74C3C", "Fournisseur": "#2ECC71"}

def generer_aleatoire_brut(n, p):
    est_oriente = random.choice([True, False])
    
    if est_oriente:
        G = nx.DiGraph()
    else:
        G = nx.Graph()
        
    G.add_nodes_from(range(n))
    
    # Remplissage selon le modèle d'Erdős-Rényi manuel
    if est_oriente:
        for u in range(n):
            for v in range(n):
                if u != v and random.random() < p:
                    G.add_edge(u, v)
    else:
        for u in range(n):
            for v in range(u + 1, n):
                if random.random() < p:
                    G.add_edge(u, v)
                    
    # Ajout aléatoire de boucles
    for v in range(n):
        if random.random() < 0.25:
            G.add_edge(v, v)
            
    return G

def transformer_en_connexe_simple_manuel(G_brut):

    n = G_brut.number_of_nodes()
    G_prime = nx.Graph()
    G_prime.add_nodes_from(range(n))
    
    for u, v in G_brut.edges():
        if u != v:  # Filtre manuel anti-boucle
            G_prime.add_edge(u, v) # Devient automatiquement non-orienté et unique
            
    visite = [False] * n
    composantes = []
    
    for sommet in range(n):
        if not visite[sommet]:
            composante_actuelle = []
            pile = [sommet]
            while pile:
                u = pile.pop()
                if not visite[u]:
                    visite[u] = True
                    composante_actuelle.append(u)
                    # Exploration des voisins dans le nouveau G_prime
                    for voisin in G_prime.neighbors(u):
                        if not visite[voisin]:
                            pile.append(voisin)
            composantes.append(composante_actuelle)
            
    # On relie la composante i à la composante i+1 par un pont aléatoire
    if len(composantes) > 1:
        for i in range(len(composantes) - 1):
            u = random.choice(composantes[i])
            v = random.choice(composantes[i+1])
            G_prime.add_edge(u, v)
            
    for v in G_prime.nodes():
        G_prime.nodes[v]['label'] = random.choices(LABELS, weights=[0.6, 0.25, 0.15])[0]
        
    return G_prime

def est_clique(G, groupe):
    groupe = list(groupe)
    for i in range(len(groupe)):
        for j in range(i + 1, len(groupe)):
            if not G.has_edge(groupe[i], groupe[j]):
                return False
    return True

def detecter(G, taille_min=3):
    suspects = []
    vus = set()
    for u in G.nodes():
        voisins = list(G.neighbors(u))
        candidats = [v for v in voisins if set(G.neighbors(v)) & set(voisins)]
        groupe = {u} | set(candidats)
        changed = True
        while changed:
            changed = False
            for v in list(groupe):
                if len(set(G.neighbors(v)) & groupe) < len(groupe) - 1:
                    groupe.remove(v)
                    changed = True
                    break
        if len(groupe) >= taille_min and est_clique(G, groupe):
            cle = frozenset(groupe)
            if cle not in vus:
                vus.add(cle)
                suspects.append(G.subgraph(groupe).copy())
    return suspects

def afficher(G, suspects):
    pos = nx.spring_layout(G, seed=42)
    noeuds_suspects = {v for H in suspects for v in H.nodes()}
    aretes_suspectes = [(u, v) for H in suspects for u, v in H.edges()]

    fig, ax = plt.subplots(figsize=(12, 8))
    ax.set_facecolor("#1a1a2e")
    fig.patch.set_facecolor("#1a1a2e")

    nx.draw_networkx_edges(G, pos, ax=ax, edge_color="#444466", alpha=0.5)
    if aretes_suspectes:
        nx.draw_networkx_edges(G, pos, edgelist=aretes_suspectes, ax=ax, edge_color="#FF6B6B", width=2.5)
    if noeuds_suspects:
        nx.draw_networkx_nodes(G, pos, nodelist=list(noeuds_suspects), ax=ax,
                               node_color="#FF0000", node_size=600, alpha=0.25)

    node_colors = [COLORS.get(G.nodes[v]['label'], '#aaa') for v in G.nodes()]
    nx.draw_networkx_nodes(G, pos, ax=ax, node_color=node_colors, node_size=350)
    nx.draw_networkx_labels(G, pos, ax=ax, font_size=7, font_color="white")

    legende = [mpatches.Patch(color=c, label=l) for l, c in COLORS.items()]
    legende.append(mpatches.Patch(color="#FF6B6B", label="Sous-graphe suspect"))
    ax.legend(handles=legende, facecolor="#2a2a4e", labelcolor="white", fontsize=9)
    ax.set_title(f"Détection de fraude — {G.number_of_nodes()} nœuds", color="white", fontsize=13)
    ax.axis("off")
    plt.tight_layout()
    plt.savefig("graphe_fraude.png", dpi=150, bbox_inches="tight")
    print("Graphe sauvegardé : graphe_fraude.png")

def exporter_neo4j(G, suspects, password, uri="bolt://localhost:7687"):
    try:
        driver = GraphDatabase.driver(uri, auth=("neo4j", password))
        noeuds_suspects = {v for H in suspects for v in H.nodes()}
        aretes_suspectes = {(min(u,v), max(u,v)) for H in suspects for u, v in H.edges()}

        with driver.session(database="neo4j") as session:
            session.run("MATCH (n) DETACH DELETE n")
            for v in G.nodes():
                label = G.nodes[v]['label']
                suspect = v in noeuds_suspects
                session.run(
                    f"CREATE (:{label} {{nodeId: $id, suspect: $suspect}})",
                    id=v, suspect=suspect
                )

        with driver.session(database="neo4j") as session:
            for u, v in G.edges():
                t = "TRANSACTION_SUSPECTE" if (min(u,v), max(u,v)) in aretes_suspectes else "TRANSACTION"
                session.run(
                    "MATCH (a {nodeId: $u}), (b {nodeId: $v}) "
                    "MERGE (a)-[:CONNECTED {type: $t}]->(b) "
                    "MERGE (a)<-[:CONNECTED {type: $t}]-(b)",
                    u=u, v=v, t=t
                )
        driver.close()
        print("Export Neo4j terminé.")
    except Exception as e:
        print(f"Impossible de se connecter à Neo4j : {e}")

if __name__ == "__main__":
    import math
    n = int(input("Nombre de sommets : "))
    p_rec = round(2 * math.log(n) / n, 2) if n > 0 else 0.5
    saisie = input(f"Probabilité p [recommandé {p_rec}] : ").strip()
    p = float(saisie) if saisie else p_rec
    password = input("Mot de passe Neo4j: ")

    G_brut = generer_aleatoire_brut(n, p)
    G = transformer_en_connexe_simple_manuel(G_brut)

    suspects = detecter(G, taille_min=3)

    print(f"\nSommets finaux : {G.number_of_nodes()}, Arêtes : {G.number_of_edges()}")
    print(f"Sous-graphes suspects : {len(suspects)}")
    for i, H in enumerate(suspects, 1):
        membres = ", ".join(f"{v}({G.nodes[v]['label'][0]})" for v in sorted(H.nodes()))
        print(f"  [{i}] taille={H.number_of_nodes()} → {{{membres}}}")

    afficher(G, suspects)
    if password:
        exporter_neo4j(G, suspects, password)
