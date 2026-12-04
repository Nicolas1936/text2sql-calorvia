"""Tests de la validation SQL : ce qui passe, ce qui est refusé, la limite de lignes,
les noms de tables et de colonnes."""
import pytest

from calorvia_t2sql.mcp_server.validation import InvalidSQL, validate

# Limite de lignes passée à validate dans tous les tests.
MAX_ROWS = 500


# --- Ce qui doit être accepté, et le SQL réécrit qui en sort -------------------------

@pytest.mark.parametrize(
    "sql, dialect, expected",
    [
        # Limite absente : on l'ajoute, dans la syntaxe du dialecte.
        ("SELECT * FROM VTE_FACT", "tsql", "SELECT TOP 500 * FROM VTE_FACT"),
        ("SELECT * FROM ecriture", "postgres", "SELECT * FROM ecriture LIMIT 500"),
        # Limite raisonnable : on la garde.
        ("SELECT TOP 5 * FROM VTE_FACT", "tsql", "SELECT TOP 5 * FROM VTE_FACT"),
        ("SELECT * FROM ecriture LIMIT 5", "postgres", "SELECT * FROM ecriture LIMIT 5"),
        # Limite trop haute : on la ramène à MAX_ROWS.
        ("SELECT TOP 9999 * FROM VTE_FACT", "tsql", "SELECT TOP 500 * FROM VTE_FACT"),
        ("SELECT * FROM ecriture LIMIT 9999", "postgres", "SELECT * FROM ecriture LIMIT 500"),
        # Un ';' final et la casse ne gênent pas.
        ("select * from ecriture;", "postgres", "SELECT * FROM ecriture LIMIT 500"),
    ],
)
def test_accepted(sql, dialect, expected):
    assert validate(sql, dialect, MAX_ROWS) == expected


def test_cte_is_accepted():
    # sqlglot rattache le WITH au SELECT final : l'arbre reste un Select, il passe.
    result = validate("WITH a AS (SELECT 1 AS x) SELECT * FROM a", "postgres", MAX_ROWS)
    assert result.endswith("LIMIT 500")


# --- Ce qui doit être refusé ---------------------------------------------------------

# Liste blanche : tout ce qui n'est pas un SELECT est refusé. Un échantillon d'ordres
# suffit, il n'y a pas de liste d'ordres interdits à tenir à jour.
@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM ecriture",
        "UPDATE ecriture SET libelle = 'x'",
        "INSERT INTO ecriture VALUES (1)",
        "DROP TABLE ecriture",
        "TRUNCATE TABLE ecriture",
        "CREATE TABLE t (id INT)",
    ],
)
def test_non_select_is_refused(sql):
    with pytest.raises(InvalidSQL, match="Only a SELECT"):
        validate(sql, "postgres", MAX_ROWS)


def test_two_statements_are_refused():
    # Injection classique : un SELECT inoffensif, puis un ordre destructeur après le ';'.
    with pytest.raises(InvalidSQL, match="Exactly one statement"):
        validate("SELECT 1; DROP TABLE ecriture", "postgres", MAX_ROWS)


def test_select_into_is_refused():
    # L'arbre est un Select, mais en SQL Server cette requête crée la table « copie ».
    with pytest.raises(InvalidSQL, match="INTO"):
        validate("SELECT * INTO copie FROM VTE_FACT", "tsql", MAX_ROWS)


def test_exec_is_refused_on_tsql():
    # xp_cmdshell lance une commande système sur le serveur : le cas le plus grave en T-SQL.
    with pytest.raises(InvalidSQL):
        validate("EXEC xp_cmdshell 'dir'", "tsql", MAX_ROWS)


def test_misspelled_keyword_is_refused():
    # sqlglot ne lève pas d'erreur de syntaxe ici : il lit « SELEC » comme une commande
    # inconnue, que la liste blanche refuse. La vraie erreur de syntaxe est testée
    # dans test_real_syntax_error_is_refused.
    with pytest.raises(InvalidSQL, match="Only a SELECT"):
        validate("SELEC * FORM ecriture", "postgres", MAX_ROWS)


# Ici sqlglot ne peut pas lire la requête : c'est la branche ParseError de validate.
# Le message de sqlglot (« Expecting ) », avec ligne et colonne) aide l'agent à corriger.
@pytest.mark.parametrize(
    "sql, dialect",
    [
        ("SELECT * FROM VTE_FACT WHERE FAC_ID = (1", "tsql"),          # parenthèse non fermée
        ("SELECT * FROM ecriture WHERE id = (1", "postgres"),
    ],
)
def test_real_syntax_error_is_refused(sql, dialect):
    with pytest.raises(InvalidSQL, match="SQL syntax error"):
        validate(sql, dialect, MAX_ROWS)


def test_unknown_dialect_is_refused():
    with pytest.raises(InvalidSQL, match="Unknown dialect"):
        validate("SELECT 1", "mysql", MAX_ROWS)


# --- Cas limites -----------------------------------------------------------------------

def test_comment_cannot_hide_a_statement():
    # Le DELETE reste dans un commentaire : il ne sera jamais exécuté.
    # sqlglot garde le commentaire en le réécrivant en /* ... */ : on vérifie que
    # DELETE n'apparaît pas avant, dans le SQL qui sera exécuté.
    result = validate("SELECT * FROM ecriture -- DELETE FROM ecriture", "postgres", MAX_ROWS)
    assert "DELETE" not in result.split("/*")[0]


def test_union_is_currently_refused():
    # Choix assumé : strict d'abord. À revoir si l'agent en a besoin (voir RAPPORT.md).
    # L'arbre d'un UNION est un Union, pas un Select : la liste blanche le refuse.
    with pytest.raises(InvalidSQL):
        validate("SELECT 1 AS x UNION SELECT 2", "postgres", MAX_ROWS)


# --- Tables et colonnes existantes (schéma fictif, sans base) -------------------------
# Avec un schéma, validate vérifie aussi les noms. Si l'agent invente un nom, il reçoit
# un message qui l'aide à se corriger (suggestion, outil à appeler).

# Même forme que Schema dans validation.py : {schéma: {table: {colonne: type}}}.
# Les types ne sont pas vérifiés. VTE_FACT et VTE_FACT_LIG ont des noms proches (pour
# les suggestions), VTE_FACT et CLI_CLIENT partagent CLI_ID (pour la jointure).
SCHEMA = {"dbo": {
    "VTE_FACT": {"FAC_ID": "int", "FAC_NUM": "nvarchar", "FAC_TYPE": "nvarchar",
                 "FAC_MT_HT": "decimal", "CLI_ID": "int"},
    "VTE_FACT_LIG": {"FL_ID": "int", "FAC_ID": "int", "FL_QTE": "decimal"},
    "CLI_CLIENT": {"CLI_ID": "int", "CLI_NOM": "nvarchar"},
}}


# Requêtes justes qu'un contrôle naïf (chercher chaque nom dans le schéma) refuserait :
# alias, CTE, colonnes calculées. D'où l'usage de qualify dans _check_columns.
@pytest.mark.parametrize("sql", [
    "SELECT FAC_NUM FROM VTE_FACT",
    "select fac_num from vte_fact",                       # la casse ne compte pas
    "SELECT FAC_NUM FROM dbo.VTE_FACT",                   # avec le schéma
    # Les alias f et c sont rattachés à leur table.
    "SELECT f.FAC_NUM, c.CLI_NOM FROM VTE_FACT f JOIN CLI_CLIENT c ON c.CLI_ID = f.CLI_ID",
    # n est un alias du SELECT, pas une colonne de la table.
    "SELECT FAC_TYPE, COUNT(*) AS n FROM VTE_FACT GROUP BY FAC_TYPE ORDER BY n DESC",
    # x est une CTE, absente du schéma ; tot est une colonne de cette CTE.
    "WITH x AS (SELECT CLI_ID, SUM(FAC_MT_HT) AS tot FROM VTE_FACT GROUP BY CLI_ID) SELECT tot FROM x",
    "SELECT * FROM VTE_FACT",                             # aucune colonne nommée
    "SELECT 1",                                           # aucune table
])
def test_known_names_pass(sql):
    # Pas d'assert : le test passe si validate ne lève pas d'erreur.
    validate(sql, "tsql", MAX_ROWS, SCHEMA)


def test_unknown_table_suggests_names():
    # match est une regex cherchée dans le message : le nom fautif, puis la suggestion
    # trouvée par difflib.
    with pytest.raises(InvalidSQL, match="Unknown table 'VTE_FACTURE'.*VTE_FACT"):
        validate("SELECT * FROM VTE_FACTURE", "tsql", MAX_ROWS, SCHEMA)


def test_unknown_column():
    # Le début du message vient de sqlglot, qui met les noms en minuscules (d'où
    # fac_montant). La fin, avec get_table_card, est ajoutée par _check_columns.
    with pytest.raises(InvalidSQL, match="fac_montant.*get_table_card"):
        validate("SELECT FAC_MONTANT FROM VTE_FACT", "tsql", MAX_ROWS, SCHEMA)


def test_unknown_qualified_column():
    # Avec un alias, sqlglot renvoie un autre message (« Unknown column: ... ») :
    # on ne vérifie que le nom, commun aux deux formes.
    with pytest.raises(InvalidSQL, match="cli_nomm"):
        validate("SELECT c.CLI_NOMM FROM CLI_CLIENT c", "tsql", MAX_ROWS, SCHEMA)


def test_column_of_another_table():
    # CLI_NOM existe, mais dans CLI_CLIENT : la vérification se fait table par table,
    # pas sur l'ensemble des colonnes de la base.
    with pytest.raises(InvalidSQL, match="cli_nom"):
        validate("SELECT CLI_NOM FROM VTE_FACT", "tsql", MAX_ROWS, SCHEMA)