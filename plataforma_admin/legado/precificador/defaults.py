from __future__ import annotations


SOURCE_NOTE = (
    "Classificação demonstrativa inicial por NCM. "
    "Revisar parâmetros fiscais e comerciais com a contabilidade antes do uso."
)

DEFAULT_NCM_GROUPS = [
    {
        "id": "nutricao",
        "name": "Liberado nutrição",
        "target_margin_pct": 20,
        "reference_markup_pct": 50,
        "description": "Chocolates, cereais, proteínas e suplementos. Markup de referência com Simples Nacional.",
    },
    {
        "id": "leites",
        "name": "Leites",
        "target_margin_pct": 10,
        "reference_markup_pct": 25,
        "description": "Leites e preparações lácteas.",
    },
    {
        "id": "oficinais_hospitalares",
        "name": "Liberado oficinais e hospitalares",
        "target_margin_pct": 25,
        "reference_markup_pct": 60,
        "description": "Soros, águas oxigenadas, sondas, curativos e materiais hospitalares.",
    },
    {
        "id": "ortopedicos",
        "name": "Liberado ortopédicos",
        "target_margin_pct": 20,
        "reference_markup_pct": 45,
        "description": "Cintas, palmilhas, meia-calça e artigos ortopédicos.",
    },
    {
        "id": "chas",
        "name": "Chás",
        "target_margin_pct": 15,
        "reference_markup_pct": 35,
        "description": "Chás, ervas e especiarias.",
    },
    {
        "id": "perfumaria",
        "name": "Perfumaria",
        "target_margin_pct": 20,
        "reference_markup_pct": 45,
        "description": "Higiene, beleza, cosméticos e perfumaria em geral.",
    },
    {
        "id": "perfumaria_fralda",
        "name": "Perfumaria - Fralda",
        "target_margin_pct": 18,
        "reference_markup_pct": 40,
        "description": "Fraldas e absorventes.",
    },
    {
        "id": "geladeira",
        "name": "Geladeira",
        "target_margin_pct": 15,
        "reference_markup_pct": 35,
        "description": "Água, refrigerantes e energéticos.",
    },
]


def default_group_for_rule(pattern: str, description: str) -> str:
    text = description.casefold()
    if pattern.startswith(("220110", "2202")):
        return "geladeira"
    if pattern.startswith("040221"):
        return "leites"
    if pattern.startswith(("0902", "0909", "0910", "1211")):
        return "chas"
    if pattern.startswith("9619"):
        return "perfumaria_fralda"
    if pattern.startswith(("6115", "6212", "6406", "902110")):
        return "ortopedicos"
    if pattern.startswith(
        ("3005", "3006", "3822", "4015", "560121", "901831", "901832", "901839", "901890")
    ) or any(word in text for word in ("sonda", "cateter", "curativo", "hospital")):
        return "oficinais_hospitalares"
    if pattern.startswith(
        ("1804", "1805", "1806", "19011030", "190190", "1904", "200811", "2106", "230240", "292529")
    ) or any(word in text for word in ("chocolate", "cereal", "proteína", "suplement")):
        return "nutricao"
    if pattern.startswith(
        ("3301", "3303", "3304", "3305", "3306", "3307", "340111", "340120", "340130",
         "401410", "481810", "481820", "56012190", "6704", "821210", "821220", "821420",
         "960321", "960329", "960330", "9615", "9616")
    ):
        return "perfumaria"
    return ""


DEFAULT_PROFILES = [
    {
        "id": "integral_17_pis_cofins",
        "name": "ICMS 17% + PIS/Cofins",
        "color": "#70AD47",
        "icms_pct": 17,
        "pis_cofins_pct": 3.65,
        "ampara_pct": 0,
        "description": "Perfil tributário demonstrativo.",
    },
    {
        "id": "icms_17_sem_pis_cofins",
        "name": "Somente ICMS 17%",
        "color": "#FFC000",
        "icms_pct": 17,
        "pis_cofins_pct": 0,
        "ampara_pct": 0,
        "description": "Perfil tributário demonstrativo.",
    },
    {
        "id": "icms_12_pis_cofins",
        "name": "ICMS 12% + PIS/Cofins",
        "color": "#ED7D31",
        "icms_pct": 12,
        "pis_cofins_pct": 3.65,
        "ampara_pct": 0,
        "description": "Perfil tributário demonstrativo.",
    },
    {
        "id": "icms_17_ampara",
        "name": "ICMS 17% + Adicional 2%",
        "color": "#4472C4",
        "icms_pct": 17,
        "pis_cofins_pct": 0,
        "ampara_pct": 2,
        "description": "Perfil tributário demonstrativo.",
    },
    {
        "id": "apenas_pis_cofins",
        "name": "Somente PIS/Cofins",
        "color": "#00B0F0",
        "icms_pct": 0,
        "pis_cofins_pct": 3.65,
        "ampara_pct": 0,
        "description": "Perfil tributário demonstrativo.",
    },
    {
        "id": "sem_tributacao_saida",
        "name": "Sem ICMS/PIS/Cofins na saída",
        "color": "#FF0000",
        "icms_pct": 0,
        "pis_cofins_pct": 0,
        "ampara_pct": 0,
        "description": "Perfil tributário demonstrativo.",
    },
]


GREEN_RULES = [
    ("04090000", "Mel"),
    ("04109000", "Própolis"),
    ("0902", "Chás"),
    ("0909", "Chás e especiarias"),
    ("0910", "Chás e especiarias"),
    ("1211", "Plantas, chás e henna"),
    ("11041200", "Aveia"),
    ("1204", "Linhaça"),
    ("13021999", "Florais"),
    ("14049090", "Bucha vegetal"),
    ("15060000", "Óleo de avestruz"),
    ("15153000", "Óleo de rícino"),
    ("1704", "Gomas de mascar e pastilhas"),
    ("18040000", "Manteiga de cacau"),
    ("18050000", "Cacau em pó"),
    ("1806", "Chocolate contendo cacau"),
    ("19011030", "Mucilon"),
    ("19019090", "Complementos alimentares"),
    ("1904", "Barra de cereais e granola"),
    ("20052000", "Chips de batata"),
    ("20081100", "Pasta de amendoim"),
    ("2106", "Complementos alimentares e concentrados de proteína"),
    ("23024000", "Farelo de aveia"),
    ("24049200", "Produtos de nicotina"),
    ("2905", "Glicerina e xilitol"),
    ("29252990", "Creatina"),
    ("30069110", "Bolsas para ostomia"),
    ("30069190", "Géis e artigos médicos"),
    ("33029019", "Essência concentrada"),
    ("34011110", "Sabões medicinais"),
    ("34029090", "Preparações de limpeza"),
    ("34070020", "Ceras odontológicas"),
    ("35051000", "Amidos modificados"),
    ("3506", "Colas e adesivos"),
    ("3808", "Inseticidas, repelentes e antissépticos"),
    ("38221910", "Reagentes de diagnóstico"),
    ("38221920", "Reagentes de diagnóstico"),
    ("38229000", "Reagentes de diagnóstico"),
    ("39123119", "Bolsa termo gel"),
    ("39229000", "Touca de cetim"),
    ("39233090", "Embalagens plásticas"),
    ("39241000", "Artigos domésticos de plástico"),
    ("39249000", "Artigos de higiene de plástico"),
    ("3926", "Outras obras de plástico"),
    ("4009", "Garrote"),
    ("4015", "Luvas de látex"),
    ("4016", "Outras obras de borracha"),
    ("4202", "Malas e maletas"),
    ("4421", "Outras obras de madeira"),
    ("4819", "Coletor de lixo"),
    ("56012110", "Algodão"),
    ("6115", "Meias-calças"),
    ("6117", "Acessórios de vestuário"),
    ("6209", "Vestuário para bebês"),
    ("6212", "Sutiãs, cintas e espartilhos"),
    ("6301", "Cobertores e mantas"),
    ("6307", "Outros artigos confeccionados"),
    ("6406", "Partes de calçados"),
    ("6704", "Cílios postiços"),
    ("6805", "Abrasivos"),
    ("7114", "Artigos folheados"),
    ("7117", "Bijuterias"),
    ("7615", "Artigos de cozinha de alumínio"),
    ("82121010", "Navalhas"),
    ("8213", "Tesouras"),
    ("84231000", "Balanças para pessoas"),
    ("84796000", "Umidificador"),
    ("8506", "Pilhas"),
    ("85098090", "Escova elétrica"),
    ("8510", "Aparelhos para cabelo"),
    ("8516", "Difusor e chapinha"),
    ("85437099", "Removedor de cravos"),
    ("90183921", "Sondas e cateteres"),
    ("90183929", "Sondas e cateteres"),
    ("65050031", "Artigos de uso pessoal"),
    ("90189069", "Aparelhos de pressão arterial"),
    ("90189099", "Instrumentos médicos"),
    ("9019", "Aparelhos de massagem e respiratórios"),
    ("96170010", "Recipientes térmicos"),
    ("90251111", "Termômetro de banho"),
    ("90278999", "Aparelhos de análise"),
    ("9503", "Brinquedos"),
    ("96034090", "Escovas e pincéis para pintar"),
    ("96039000", "Outras escovas"),
]


YELLOW_RULES = [
    ("07142000", "Chips de batata-doce"),
    ("0801", "Castanhas"),
    ("0802", "Nozes"),
    ("0806", "Uva-passa"),
    ("0813", "Ameixa seca"),
    ("1513", "Óleo de coco"),
    ("04022110", "Leite"),
    ("19011010", "Preparações alimentícias infantis"),
    ("19011090", "Outras preparações alimentícias"),
    ("22011000", "Água"),
    ("90213940", "Protetor de mamilo de silicone"),
]


ORANGE_RULES = [
    ("19053200", "Waffles e wafers, incluindo Trento"),
]


BLUE_RULES = [
    ("33074900", "Preparações para perfumar ambientes"),
    ("34060000", "Velas e artigos semelhantes"),
]


CYAN_RULES = [
    ("29362490", "Dexpantenol"),
    ("29362990", "Vitaminas e imunoglucan"),
    ("30051020", "Curativos"),
    ("30051030", "Curativos"),
    ("30051090", "Curativos"),
    ("30059090", "Curativos"),
    ("30067000", "Preparações em gel"),
    ("3301", "Óleos essenciais"),
    ("34013000", "Preparações para lavagem da pele"),
    ("39241000", "Mamadeiras de plástico"),
    ("39249000", "Artigos de higiene de plástico"),
    ("40149010", "Bolsa para gelo ou água quente"),
    ("40149090", "Chupetas e bicos"),
    ("48182000", "Lenços e toalhas de mão"),
    ("56012190", "Hastes flexíveis"),
    ("82121020", "Aparelhos de barbear"),
    ("82122010", "Lâminas de barbear"),
    ("82142000", "Utensílios de manicure"),
    ("901831", "Seringas"),
    ("9018321", "Agulhas para seringas"),
    ("90251990", "Termômetros digitais"),
    ("96032900", "Escovas para cabelo e unhas"),
    ("96033000", "Pincéis para cosméticos"),
    ("9615", "Pentes e acessórios para cabelo"),
    ("9616", "Esponjas para cosméticos"),
    ("9619", "Fraldas e absorventes"),
    ("40141000", "Preservativos"),
    ("90183921", "Sonda para nutrição enteral"),
]


RED_RULES = [
    ("2202", "Refrigerantes e energéticos"),
    ("30021590", "Produtos imunológicos"),
    ("30024125", "Vacinas"),
    ("30024129", "Vacinas"),
    ("30024992", "Preparações com microrganismos"),
    ("30024999", "Outros produtos imunológicos"),
    ("30051010", "Pensos impregnados, incluindo Salonpas"),
    ("30066000", "Contraceptivos químicos"),
    ("3303", "Perfumes e águas-de-colônia"),
    ("3304", "Produtos de beleza e maquiagem"),
    ("3305", "Preparações capilares"),
    ("3306", "Preparações de higiene bucal"),
    ("33071000", "Preparações para barbear"),
    ("330720", "Desodorantes e antiperspirantes"),
    ("33079000", "Depilatórios e soluções para lentes"),
    ("34011190", "Sabões de toucador"),
    ("34012010", "Sabões em outras formas"),
    ("48181000", "Papel higiênico"),
    ("49011000", "Livros"),
    ("96032100", "Escovas de dentes"),
    ("90211010", "Artigos ortopédicos"),
    ("90211020", "Artigos para fraturas"),
]


def default_rules() -> list[dict[str, object]]:
    grouped = [
        ("integral_17_pis_cofins", GREEN_RULES),
        ("icms_17_sem_pis_cofins", YELLOW_RULES),
        ("icms_12_pis_cofins", ORANGE_RULES),
        ("icms_17_ampara", BLUE_RULES),
        ("apenas_pis_cofins", CYAN_RULES),
        ("sem_tributacao_saida", RED_RULES),
    ]
    rules: list[dict[str, object]] = []
    for profile_id, entries in grouped:
        for pattern, description in entries:
            rules.append(
                {
                    "pattern": pattern,
                    "description": description,
                    "profile_id": profile_id,
                    "target_margin_pct": 15,
                    "exclusions": [],
                    "source": SOURCE_NOTE,
                    "effective_from": "2023-10-30",
                    "effective_to": "",
                    "review_required": True,
                    "group_id": default_group_for_rule(pattern, description),
                }
            )
    return rules
