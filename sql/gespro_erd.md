# GESPRO – Schéma relationnel

La base déclare 41 clés étrangères : ce sont exactement les 41 liens ci-dessous (vérifié le 7 décembre 2026 dans `sys.foreign_key_columns`). `get_table_card` les renvoie dans `foreign_keys`.
`PAR_CODE` (table de codes) n'est reliée à rien : aucune clé étrangère ne la vise.

```mermaid
erDiagram
    SOC_SITE {
        int SIT_ID PK
        nvarchar SIT_CODE
        nvarchar SIT_LIB
        nvarchar SIT_TYPE
    }
    PAR_CODE {
        nvarchar COD_TYPE PK
        nvarchar COD_VAL PK
        nvarchar COD_LIB
    }
    ART_FAMILLE {
        nvarchar FAM_CODE PK
        nvarchar FAM_LIB
    }
    FRN_FOURNISSEUR {
        int FRN_ID PK
        nvarchar FRN_CODE
        nvarchar FRN_NOM
    }
    ART_ARTICLE {
        int ART_ID PK
        nvarchar ART_CODE
        nvarchar ART_LIB
        nvarchar FAM_CODE FK
        int SIT_ID_PROD FK
        int FRN_ID_PRINC FK
    }
    ART_TARIF {
        int TAR_ID PK
        int ART_ID FK
        int CLI_ID FK
        decimal TAR_PRIX
    }
    ART_NOMENC {
        int NOM_ID PK
        int ART_ID_PF FK
        int ART_ID_COMP FK
        decimal NOM_QTE
    }
    VDR_VENDEUR {
        int VDR_ID PK
        nvarchar VDR_NOM
    }
    CLI_CLIENT {
        int CLI_ID PK
        nvarchar CLI_CODE
        nvarchar CLI_NOM
        int VDR_ID FK
    }
    VTE_CDE {
        int CDE_ID PK
        nvarchar CDE_NUM
        int CLI_ID FK
        int VDR_ID FK
        int SIT_ID_EXP FK
        decimal CDE_MT_HT
    }
    VTE_CDE_LIG {
        int LIG_ID PK
        int CDE_ID FK
        int ART_ID FK
        decimal LIG_QTE
    }
    VTE_FACT {
        int FAC_ID PK
        nvarchar FAC_NUM
        int CLI_ID FK
        int CDE_ID FK
        int FAC_ID_ORIG FK
        decimal FAC_MT_HT
    }
    VTE_FACT_LIG {
        int FL_ID PK
        int FAC_ID FK
        int ART_ID FK
        int LIG_ID FK
        decimal FL_MT_HT
    }
    ACH_CDE {
        int AC_ID PK
        nvarchar AC_NUM
        int FRN_ID FK
        int SIT_ID FK
    }
    ACH_CDE_LIG {
        int ACL_ID PK
        int AC_ID FK
        int ART_ID FK
        decimal ACL_QTE
    }
    ACH_RECEP {
        int REC_ID PK
        nvarchar REC_NUM
        int AC_ID FK
        int SIT_ID FK
    }
    ACH_RECEP_LIG {
        int RL_ID PK
        int REC_ID FK
        int ACL_ID FK
        int ART_ID FK
        decimal RL_QTE_RECUE
    }
    ACH_FACT {
        int AF_ID PK
        int FRN_ID FK
        int AC_ID FK
        int REC_ID FK
        decimal AF_MT_HT
    }
    PRD_OF {
        int OF_ID PK
        nvarchar OF_NUM
        int ART_ID FK
        int SIT_ID FK
    }
    LOG_TRANSP {
        int TRP_ID PK
        nvarchar TRP_NOM
    }
    LOG_EXPED {
        int EXP_ID PK
        int CDE_ID FK
        int FAC_ID FK
        int SIT_ID FK
        int TRP_ID FK
    }
    STK_MVT {
        int MVT_ID PK
        int ART_ID FK
        int SIT_ID FK
        decimal MVT_QTE
    }
    STK_ETAT {
        int ART_ID PK, FK
        int SIT_ID PK, FK
        decimal STK_QTE
    }

    ART_FAMILLE ||--o{ ART_ARTICLE : "FAM_CODE"
    SOC_SITE ||--o{ ART_ARTICLE : "site de prod"
    FRN_FOURNISSEUR ||--o{ ART_ARTICLE : "fournisseur princ."
    ART_ARTICLE ||--o{ ART_TARIF : ""
    CLI_CLIENT |o--o{ ART_TARIF : ""
    ART_ARTICLE ||--o{ ART_NOMENC : "produit fini"
    ART_ARTICLE ||--o{ ART_NOMENC : "composant"
    VDR_VENDEUR |o--o{ CLI_CLIENT : ""
    CLI_CLIENT ||--o{ VTE_CDE : ""
    VDR_VENDEUR |o--o{ VTE_CDE : ""
    SOC_SITE |o--o{ VTE_CDE : "site expéd."
    VTE_CDE ||--o{ VTE_CDE_LIG : ""
    ART_ARTICLE ||--o{ VTE_CDE_LIG : ""
    CLI_CLIENT ||--o{ VTE_FACT : ""
    VTE_CDE |o--o{ VTE_FACT : ""
    VTE_FACT |o--o{ VTE_FACT : "avoir -> origine"
    VTE_FACT ||--o{ VTE_FACT_LIG : ""
    ART_ARTICLE ||--o{ VTE_FACT_LIG : ""
    VTE_CDE_LIG |o--o{ VTE_FACT_LIG : ""
    FRN_FOURNISSEUR ||--o{ ACH_CDE : ""
    SOC_SITE |o--o{ ACH_CDE : ""
    ACH_CDE ||--o{ ACH_CDE_LIG : ""
    ART_ARTICLE ||--o{ ACH_CDE_LIG : ""
    ACH_CDE ||--o{ ACH_RECEP : ""
    SOC_SITE |o--o{ ACH_RECEP : ""
    ACH_RECEP ||--o{ ACH_RECEP_LIG : ""
    ACH_CDE_LIG ||--o{ ACH_RECEP_LIG : ""
    ART_ARTICLE ||--o{ ACH_RECEP_LIG : ""
    FRN_FOURNISSEUR ||--o{ ACH_FACT : ""
    ACH_CDE |o--o{ ACH_FACT : ""
    ACH_RECEP |o--o{ ACH_FACT : ""
    ART_ARTICLE ||--o{ PRD_OF : ""
    SOC_SITE |o--o{ PRD_OF : ""
    VTE_CDE ||--o{ LOG_EXPED : ""
    VTE_FACT |o--o{ LOG_EXPED : ""
    SOC_SITE |o--o{ LOG_EXPED : ""
    LOG_TRANSP |o--o{ LOG_EXPED : ""
    ART_ARTICLE ||--o{ STK_MVT : ""
    SOC_SITE ||--o{ STK_MVT : ""
    ART_ARTICLE ||--o{ STK_ETAT : ""
    SOC_SITE ||--o{ STK_ETAT : ""
```
