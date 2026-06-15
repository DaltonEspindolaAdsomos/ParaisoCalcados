WITH estoque AS (
    SELECT 
        posloj, 
        poscodpro, 
        poscor, 
        postam, 
        possal AS possal
    FROM 
        es003 sal 
    )
SELECT DISTINCT
    inf.notloj AS cod_loja,
    trim(loj.lojnomfan) || ' - ' || loj.lojcod AS loja_descricao_codigo,
    loj.lojcod || ' - ' || trim(loj.lojnomfan) AS loja_codigo_descricao,
    trim(gloj.glonom) || ' - ' || gloj.glocod AS loja_grupo_descricao_codigo, 
    gloj.glocod || ' - ' || trim(gloj.glonom) AS loja_grupo_codigo_descricao,
    trim(inf.procod) AS cod_produto,     
    trim(prod.procod) || ' - ' || trim(prod.prodes) AS produto_codigo_descricao,
    trim(prod.prodes) || ' - ' || trim(prod.procod) AS produto_descricao_codigo,
    trim(inf.corcod) AS cod_cor,
    trim(cor.corcod) || ' - ' || trim(cor.cordes) AS cor_codigo_descricao,
    trim(cor.cordes) || ' - ' || trim(cor.corcod) AS cor_descricao_codigo,
    trim(inf.itvtam) AS cod_tam,
    trim(prod.grucod) || ' - ' || trim(grp.grudes) AS cod_grupo,
    trim(prod.grucod) || ' - ' || trim(grp.grudes) AS grupo_codigo_descricao,
    trim(grp.grudes) || ' - ' || trim(prod.grucod) AS grupo_descricao_codigo,
    (CASE 
        WHEN CHAR_LENGTH(sgr.sgrcod::varchar) = 1 THEN '0' || sgr.sgrcod::varchar
        ELSE sgr.sgrcod::varchar
    END) || ' - ' || trim(sgr.sgrdes) AS cod_subgrupo,
    (CASE 
        WHEN CHAR_LENGTH(sgr.sgrcod::varchar) = 1 THEN '0' || sgr.sgrcod::varchar
        ELSE sgr.sgrcod::varchar
    END) || ' - ' || trim(sgr.sgrdes) AS subgrupo_codigo_descricao,
    trim(sgr.sgrdes) || ' - ' ||
    (CASE 
        WHEN CHAR_LENGTH(sgr.sgrcod::varchar) = 1 THEN '0' || sgr.sgrcod::varchar
        ELSE sgr.sgrcod::varchar
    END) AS subgrupo_descricao_codigo,
    dpt.dptcod || ' - ' || trim(dpt.dptnom) AS cod_departamento,
    dpt.dptcod || ' - ' || trim(dpt.dptnom) AS departamento_codigo_descricao,
    trim(dpt.dptnom) || ' - ' || dpt.dptcod AS departamento_descricao_codigo,
    mar.marcod || ' - ' || mar.marnom AS cod_marca,
    mar.marcod || ' - ' || mar.marnom AS marca_codigo_descricao,
    mar.marnom || ' - ' || mar.marcod AS marca_descricao_codigo,
    SUM(
        CASE
            WHEN natop.noptipmov = 'D' THEN itvqtd * -1
            ELSE itvqtd
        END
    ) OVER (
        PARTITION BY
            inf.notloj,
            inf.procod,
            inf.corcod,
            inf.itvtam
    ) AS quantidade_faturada, 
    possal AS saldo
FROM
    -- Itens da Nota Fiscal
    ve0051 inf 
    -- Nota Fiscal
    LEFT JOIN ve005 nf ON 
    inf.notloj = nf.notloj
    AND inf.notnum = nf.notnum  
    AND inf.notser = nf.notser
    -- Natureza da Operação
    LEFT JOIN ve007 natop ON
    nf.nopcod = natop.nopcod
    -- Produto
    LEFT JOIN es002 prod ON
    inf.procod = prod.procod
    -- Grupo
    LEFT JOIN es001 grp ON 
    prod.grucod = grp.grucod
    -- Subgrupo
    LEFT JOIN es014 sgr ON 
    prod.grucod = sgr.grucod 
    AND prod.sgrcod = sgr.sgrcod
    -- Cor
    LEFT JOIN es007 cor ON 
    inf.corcod = cor.corcod
    -- Marca
    LEFT JOIN es009 mar ON 
    prod.marcod = mar.marcod     
    -- Departamento
    LEFT JOIN es010 dpt ON 
    prod.dptcod = dpt.dptcod
    -- Loja 
    LEFT JOIN ge010 loj ON 
    loj.lojcod = inf.notloj
    -- lojas do Grupo de Loja
    LEFT JOIN ge0351 lloj ON 
    loj.lojcod = lloj.lojcod 
    -- Grupo de Loja
    LEFT JOIN ge035 gloj ON 
    lloj.glocod = gloj.glocod
    -- Posição Física
    LEFT JOIN estoque ee ON 
    inf.notloj = ee.posloj 
    AND trim(inf.procod) = trim(ee.poscodpro) 
    AND trim(inf.corcod) = trim(ee.poscor)
    AND trim(inf.itvtam) = trim(ee.postam)
WHERE 
    nf.notpos <> 'C' 
    AND natop.nopgerafat = 'S' 
    AND nf.notdatemi >= COALESCE(NULLIF(:emi_de, '')::date, '2017-01-01'::date)
    AND nf.notdatemi <= COALESCE(NULLIF(:emi_ate, '')::date, CURRENT_DATE)