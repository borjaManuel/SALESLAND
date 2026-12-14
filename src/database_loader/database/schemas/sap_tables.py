"""
SAP master data tables, loaded by main.py (SAP_IMPORTS).
"""

from database.schemas.table_schema import TableSchema

KNA1 = TableSchema(
    "kna1",
    """
    kunnr VARCHAR(10) PRIMARY KEY,
    land1 VARCHAR(3),
    name1 VARCHAR(35),
    ort01 VARCHAR(35),
    pstlz VARCHAR(10),
    regio VARCHAR(3),
    aufsd VARCHAR(2),
    sortl VARCHAR(10),
    stras VARCHAR(35),
    telf1 VARCHAR(16),
    name2 VARCHAR(35),
    anred VARCHAR(15),
    erdat DATE,
    ernam VARCHAR(12),
    ktokd VARCHAR(4),
    faksd VARCHAR(2),
    spras VARCHAR(2),
    stcd1 VARCHAR(16),
    kokrs VARCHAR(4),
    stceg VARCHAR(20),
    stcd5 VARCHAR(16)
""",
)

ANLA = TableSchema(
    "anla",
    """
    bukrs VARCHAR(4),
    anln1 VARCHAR(12),
    anln2 VARCHAR(4),
    anlkl VARCHAR(8),
    txt50 VARCHAR(50),
    erdat DATE,
    PRIMARY KEY (anln1, anln2)
""",
)

KNB1 = TableSchema(
    "knb1",
    """
    kunnr VARCHAR(10),
    bukrs VARCHAR(4),
    akont VARCHAR(10),
    zwels VARCHAR(10),
    zterm VARCHAR(4),
    ernam VARCHAR(12),
    sperr VARCHAR(1),
    loevm VARCHAR(1),
    erdat DATE,
    PRIMARY KEY (kunnr, bukrs)
""",
)

LFA1 = TableSchema(
    "lfa1",
    """
    lifnr VARCHAR(10) PRIMARY KEY,
    land1 VARCHAR(3),
    name1 VARCHAR(35),
    ort01 VARCHAR(35),
    pstlz VARCHAR(10),
    regio VARCHAR(3),
    stras VARCHAR(35),
    erdat DATE,
    ernam VARCHAR(12),
    ktokk VARCHAR(4),
    spras VARCHAR(3),
    stcd1 VARCHAR(16),
    stceg VARCHAR(20)
""",
)

LFB1 = TableSchema(
    "lfb1",
    """
    lifnr VARCHAR(10),
    bukrs VARCHAR(4),
    pernr VARCHAR(8),
    erdat DATE,
    ernam VARCHAR(12),
    sperr VARCHAR(1),
    loevm VARCHAR(1),
    zuawa VARCHAR(3),
    akont VARCHAR(10),
    zwels VARCHAR(10),
    zahls VARCHAR(1),
    zterm VARCHAR(4),
    qland VARCHAR(3),
    qsskz VARCHAR(3),
    PRIMARY KEY (lifnr, bukrs)
""",
)

LFBW = TableSchema(
    "lfbw",
    """
    lifnr VARCHAR(10),
    bukrs VARCHAR(4),
    witht VARCHAR(2),
    wt_withcd VARCHAR(2),
    wt_subjct VARCHAR(2),
    wt_exrt NUMERIC(5,0),
    wt_exdf VARCHAR(8),
    wt_exdt VARCHAR(8),
    wt_wtexm VARCHAR(15),
    wt_exrs VARCHAR(2),
    wt_wtstcd VARCHAR(16),
    wt_withtr VARCHAR(2),
    PRIMARY KEY (lifnr, bukrs, witht)
""",
)

PROJ = TableSchema(
    "proj",
    """
    pspid VARCHAR(24) PRIMARY KEY,
    post1 VARCHAR(40),
    vbukr VARCHAR(4),
    waers VARCHAR(5),
    plfaz DATE,
    plsez DATE,
    profl VARCHAR(7)
""",
)

SKA1 = TableSchema(
    "ska1",
    """
    ktopl VARCHAR(4),
    saknr VARCHAR(10),
    xbilk VARCHAR(1),
    erdat DATE,
    ernam VARCHAR(12),
    gvtyp VARCHAR(2),
    ktoks VARCHAR(4),
    xloev VARCHAR(1),
    xspea VARCHAR(1),
    xspeb VARCHAR(1),
    xspec VARCHAR(1),
    txt50 VARCHAR(50),
    PRIMARY KEY (ktopl, saknr)
""",
)

T003 = TableSchema(
    "t003",
    """
    blart VARCHAR(2) PRIMARY KEY,
    ltext VARCHAR(20),
    numkr VARCHAR(2),
    koars VARCHAR(5),
    stbla VARCHAR(2),
    xnetb VARCHAR(1),
    xrvup VARCHAR(1),
    xgsub VARCHAR(1),
    xmges VARCHAR(1),
    brgru VARCHAR(4),
    xmref VARCHAR(1),
    xkoaa VARCHAR(1),
    xkoad VARCHAR(1),
    xkoak VARCHAR(1),
    xkoam VARCHAR(1),
    xkoas VARCHAR(1),
    xnmrl VARCHAR(1),
    xausg VARCHAR(1),
    xdtch VARCHAR(1),
    blkls VARCHAR(1)
""",
)

T007A = TableSchema(
    "t007a",
    """
    kalsm VARCHAR(6),
    mwskz VARCHAR(2),
    mwskt VARCHAR(1),
    egbld VARCHAR(1),
    text1 VARCHAR(50),
    PRIMARY KEY (kalsm, mwskz)
""",
)

T059Z = TableSchema(
    "t059z",
    """
    land1 VARCHAR(3),
    witht VARCHAR(2),
    wt_withcd VARCHAR(2),
    text40 VARCHAR(40),
    wt_qsbase VARCHAR(3),
    wt_wtreci DECIMAL(5,2),
    PRIMARY KEY (land1, witht, wt_withcd)
""",
)

# Tablas de SAP en el orden de creación
SAP_TABLES = (
    KNA1,
    ANLA,
    KNB1,
    LFA1,
    LFB1,
    LFBW,
    PROJ,
    SKA1,
    T003,
    T007A,
    T059Z,
)
