# Entity link audit 4 sample: seed 0.23, enrichment run 14 (synonym validation)

Kept and exact groups: `benchmarks/audit_links.py --per-method 50 --seed 0.23 --method
symbol_synonym --method symbol_exact` after run 14. Dropped group: 50 links drawn with
`random.Random(23).sample` from the 1,413 run-13 `symbol_synonym` links (exported before run
14 started) whose trial no longer links that target in run 14, sorted first. The 150 items
were shuffled together and graded without their group, then unblinded. The reviewer is
Claude (an AI model), not a domain expert. Wrong links are marked WRONG; borderline calls
carry a note.

### mentioned_target / symbol_synonym (run 14, kept): 47/50 correct

- NCT00102895 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Research Study of CP-724,714 in Patients With HER2 Overexpressing Metastatic Breast Canc
- NCT01653574 | value: HER-2 -> ENSG00000141736 ERBB2 | title: A Study of Famitinib Malate in HER2-negative Metastatic Breast Cancer
- NCT01885013 | value: HER2 -> ENSG00000141736 ERBB2 | title: Myocet + Cyclophosphamide + Metformin Vs Myocet + Cyclophosphamide in 1st Line Treatment o
- NCT02065609 | value: HER2 -> ENSG00000141736 ERBB2 | title: 89ZrTrastuzumab Breast Imaging With Positron Emission Tomography
- NCT02202746 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study to Assess the Safety and Efficacy of the VEGFR-FGFR-PDGFR Inhibitor, Lucitanib, Gi
- NCT02470559 | value: HER2 -> ENSG00000141736 ERBB2 | title: Activated T-cell Therapy, Low-Dose Aldesleukin, and Sargramostim in Treating Patients With
- WRONG NCT02888327 | value: CYP3A -> ENSG00000160868 CYP3A4 | title: A Drug-Drug Interaction Study to Evaluate the Effect of AL-794 on the Pharmacokinetics of  | note: CYP3A names the subfamily (counted wrong, as in audit 3)
- NCT03036488 | value: PD-L1 -> ENSG00000120217 CD274 | title: Study of Pembrolizumab (MK-3475) Plus Chemotherapy vs Placebo Plus Chemotherapy as Neoadju
- NCT03134872 | value: PD-L1 -> ENSG00000120217 CD274 | title: A Study of SHR-1210 in Combination With Pemetrexed and Carboplatin in Subjects With Non-sq
- NCT03198052 | value: HER2 -> ENSG00000141736 ERBB2 | title: GPC3/Mesothelin/Claudin18.2/GUCY2C/B7-H3/PSCA/PSMA/MUC1/TGFβ/HER2/Lewis-Y/AXL/EGFR-CAR-T C
- NCT03238638 | value: PD-L1 -> ENSG00000120217 CD274 | title: A Study of Epacadostat + Pembrolizumab in Head and Neck Cancer Patients, Who Failed Prior 
- NCT03524235 | value: CD56 -> ENSG00000149294 NCAM1 | title: Haploidentical Stem Cell Transplant with Prophylactic Natural Killer DLI for Lymphoma, Mul
- NCT03546426 | value: PD-L1 -> ENSG00000120217 CD274 | title: Pembrolizumab Plus Autologous Dendritic Cell Vaccine in Patients with PD-L1 Negative Advan
- NCT03703466 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study of Abemaciclib (LY2835219) With and Without Food in Participants With Metastatic B
- NCT04040686 | value: HER2 -> ENSG00000141736 ERBB2 | title: HER2 Expression Detection in Breast Cancer Using 99mTc-NM-02
- WRONG NCT04290390 | value: CYP3A -> ENSG00000160868 CYP3A4 | title: Annovera™ Drug-Drug Interaction Study | note: CYP3A subfamily
- NCT04305054 | value: PD-L1 -> ENSG00000120217 CD274 | title: Substudy 02B: Safety and Efficacy of Pembrolizumab in Combination With Investigational Age
- NCT04862143 | value: HER2 -> ENSG00000141736 ERBB2 | title: Pilot Decentralized Clinical Trial in Men and Pre and Post-menopausal Women With Breast Ca
- NCT04881929 | value: HER2 -> ENSG00000141736 ERBB2 | title: Study of KN026 in Combination With Docetaxel as Neoadjuvant Therapy in HER2-positive Breas
- NCT04916236 | value: SHP2 -> ENSG00000179295 PTPN11 | title: Combination Therapy of RMC-4630 and LY3214996 in Metastatic KRAS Mutant Cancers
- NCT05103826 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study of SHR6390 Combined With Famitinib in the Treatment of ER + / HER2- Advanced Breas
- NCT05144854 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study to Evaluate the Efficacy and Safety of ONO-4538 in Combination With Ipilimumab and
- NCT05194072 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study of Felmetatug Vedotin/SGN-B7H4V in Advanced Solid Tumors
- NCT05211557 | value: B7H3 -> ENSG00000103855 CD276 | title: Study of Fully Human B7H3 CAR-T in Treating Recurrent Malignant Ovarian Cancer
- NCT05306041 | value: HER2 -> ENSG00000141736 ERBB2 | title: Neoadjuvant Endocrine Therapy +/- the PI3K Inhibitor Inavolisib in HER2+, HR+, PIK3CA Muta
- NCT05384119 | value: HER2 -> ENSG00000141736 ERBB2 | title: Phase 1b/2 Study of TTI-101 in Combination for Patients With Metastatic Hormone Receptor-P
- NCT05411380 | value: HER2 -> ENSG00000141736 ERBB2 | title: Tucidinostat Combined With Metronomic Capecitabine and Endocrine Therapy for Advanced HR-p
- NCT05429723 | value: P2X3 -> ENSG00000109991 P2RX3 | title: First-in-Human Study to Investigate the Safety and Tolerability and Pharmacokinetics of HS
- NCT05445908 | value: HER2 -> ENSG00000141736 ERBB2 | title: SKB264 +/- KL-A167 in Recurrent or Metastatic HER2-negative Breast Cancer
- NCT05631795 | value: HER2 -> ENSG00000141736 ERBB2 | title: Study to Assess the Safety of Alpelisib Plus Fulvestrant, in Men and Post-menopausal Women
- WRONG NCT05720767 | value: CYP3A -> ENSG00000160868 CYP3A4 | title: HMPL-523 CYP3A/P-gp Inhibitor and CYP Inducer Study | note: CYP3A subfamily
- NCT05754047 | value: HER2 -> ENSG00000141736 ERBB2 | title: Tumor Characteristics and Survival Rate of HER2-Low Breast Cancer Patients
- NCT05785741 | value: HER3 -> ENSG00000065361 ERBB3 | title: A Study of DB-1310 in Advanced/Metastatic Solid Tumors
- NCT06053281 | value: IL-1 -> ENSG00000125538 IL1B | title: The Role of Vitamin D in Neuroinflammatory on Drug Resistant Epilepsy | note: IL-1 beta
- NCT06062420 | value: PD-L1 -> ENSG00000120217 CD274 | title: A Platform Study of Novel Immunotherapy Combinations as First-Line Treatment in Participan
- NCT06354387 | value: PD-L1 -> ENSG00000120217 CD274 | title: Alectinib in Combination With Nivolumab in the Treatment of Recurrent or Refractory HCC Pa
- NCT06365008 | value: HER2 -> ENSG00000141736 ERBB2 | title: Sintilimab Plus FOLFIRI as Second-line Therapy for Patients With HER2-negative Advanced Ga
- NCT06548178 | value: HER2 -> ENSG00000141736 ERBB2 | title: T-DXd Versus THP for Medium-risk HER2-positive Early Breast Cancer
- NCT06662006 | value: PD-L1 -> ENSG00000120217 CD274 | title: Nal-IRI/5-FU/LV Chemotherapy Combined With PD-L1 Inhibitor and Multi-target Anti-angiogeni
- NCT06702618 | value: HER2 -> ENSG00000141736 ERBB2 | title: Evaluation of TQB3616 Capsules in a Phase II Clinical Trial for Recurrent/Metastatic Breas
- NCT06715826 | value: HER2 -> ENSG00000141736 ERBB2 | title: Target-specific immunoPET Imaging of Breast Cancer
- NCT06774222 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study of Fruquintinib Plus Chemotherapy for Postoperative Treatment of HER2-Negative Gas
- NCT07025889 | value: HER2 -> ENSG00000141736 ERBB2 | title: IBI343 Combined With Sintilimab Plus Chemotherapy in Gastric Cancer
- NCT07070232 | value: PD-L1 -> ENSG00000120217 CD274 | title: A Clinical Study to Test if an Investigational Treatment Called BNT326 is Safe and Potenti
- NCT07152236 | value: B7H3 -> ENSG00000103855 CD276 | title: Clinical Study on the Safety and Efficacy of B7H3 CAR T Cells in Patients With B7H3 Positi
- NCT07173751 | value: PD-L1 -> ENSG00000120217 CD274 | title: ROSETTA Breast-01: The Effects and Safety of Pumitamig in Patients With Triple-Negative Br
- NCT07385079 | value: PD-L1 -> ENSG00000120217 CD274 | title: Anlotinib Plus Immunotherapy and Chemoradiotherapy for High-Risk Nasopharyngeal Carcinoma
- NCT07391774 | value: HER2 -> ENSG00000141736 ERBB2 | title: Testing Whether Hormone Therapy With Ribociclib is as Effective as Chemotherapy Followed b
- NCT07466303 | value: HER2 -> ENSG00000141736 ERBB2 | title: Serplulimab Combined With Trastuzumab Rezetecan as Neoadjuvant Therapy for Triple-Negative
- NCT07750132 | value: PD-L1 -> ENSG00000120217 CD274 | title: Phase I Study of SM2275 Injection in Patients With Advanced Solid Tumors

### mentioned_target / symbol_exact (run 14): 47/50 correct

- NCT01049854 | value: CD34 -> ENSG00000174059 CD34 | title: CD34+Selection for Partially Matched Family or Matched Unrelated Adult Donor Transplant
- NCT01105403 | value: CD34 -> ENSG00000174059 CD34 | title: Exploratory Study on POL6326 in Stem Cell Mobilization
- NCT01207908 | value: IGF-1 -> ENSG00000017427 IGF1 | title: Safety and Efficacy Study of IGF-1 in Duchenne Muscular Dystrophy
- NCT01636700 | value: IL-6 -> ENSG00000136244 IL6 | title: Tramadol Infiltration for Tonsillectomy
- NCT01782664 | value: JAK-1 -> ENSG00000162434 JAK1 | title: A Dose Ranging Study to Evaluate the Safety and Efficacy of GSK2586184 in Patients With Ch
- NCT01794299 | value: CD34 -> ENSG00000174059 CD34 | title: Safety and Efficacy of Donor T-lymphocytes Depleted ex Vivo of Host Alloreactive T-cells (
- NCT01836198 | value: CYP3A4 -> ENSG00000160868 CYP3A4 | title: The Effect of Gemfibrozil, Ketoconazole and Clarithromycin on the Amount of LY2409021 in t
- NCT02053805 | value: BRCA2 -> ENSG00000139618 BRCA2 | title: Prostate Cancer Screening Among Men With High Risk Genetic Predisposition
- NCT02076633 | value: IL-2 -> ENSG00000109471 IL2 | title: Intratumoral Administration of L19IL2/L19TNF
- WRONG NCT02407054 | value: PI3 -> ENSG00000124102 PI3 | title: A Study of Enzalutamide and LY3023414 in Men With Prostate Cancer | note: PI3 kinase, linked to peptidase inhibitor 3
- NCT02858895 | value: IL4R -> ENSG00000077238 IL4R | title: Convection-Enhanced Delivery (CED) of MDNA55 in Adults With Recurrent or Progressive Gliob
- NCT02903810 | value: CD19 -> ENSG00000177455 CD19 | title: Combination Transfer of αCD19-TCRz-41BB and αCD22-TCRz-41BB CAR-T Cells for B-cell Hematol
- NCT02964585 | value: CD34 -> ENSG00000174059 CD34 | title: Role of Canagliflozin on CD34+ Cells in Patients With Type 2 Diabetes
- NCT03038230 | value: CD34 -> ENSG00000174059 CD34 | title: MCLA-117 in Acute Myelogenous Leukemia
- NCT03144583 | value: CD19 -> ENSG00000177455 CD19 | title: Pilot Study on the Infusion of ARI-0001 Cells in Patients With CD19+ Leukemia or Lymphoma 
- NCT03308786 | value: IL2 -> ENSG00000109471 IL2 | title: HIV Reservoir Reduction With Interleukin-2
- NCT03486301 | value: TLR7 -> ENSG00000196664 TLR7 | title: BDB001-101: Clinical Study of BDB001 as a Mono-therapy or in Combination With Pembrolizuma | note: TLR7/8 agonist
- NCT03573700 | value: CD19 -> ENSG00000177455 CD19 | title: Evaluation of CD19-Specific CAR Engineered Autologous T-Cells for Treatment of Relapsed/Re
- NCT03586557 | value: AQP4 -> ENSG00000171885 AQP4 | title: Effectiveness of Plasma Exchange in Treating With Severe Acute AQP4-Ab Positive Optic Neur
- NCT03854994 | value: CD19 -> ENSG00000177455 CD19 | title: CD19 CAR-T Cell Therapy for Relapsed/Refractory B-cell Lymphoma and B-cell Acute Lymphobla
- NCT03866239 | value: CEACAM5 -> ENSG00000105388 CEACAM5 | title: A Phase Ib Study to Evaluate the Safety, Efficacy, and Pharmacokinetics of Cibisatamab in 
- NCT04492033 | value: DLL4 -> ENSG00000128917 DLL4 | title: A Study of CTX-009 (ABL001) in Combination With Irinotecan or Paclitaxel in Advanced or Me
- NCT04635995 | value: CD40 -> ENSG00000101017 CD40 | title: Phase 1 Trial of LVGN7409 (CD40 Agonist Antibody) as Single Agent and Combination Therapie
- NCT04871074 | value: SV2A -> ENSG00000159164 SV2A | title: The Synapse Project
- NCT04952155 | value: IL-2 -> ENSG00000109471 IL2 | title: Low Dose IL-2 in the Treatment of Immune-associated ALS Syndrome
- NCT04953104 | value: CXCL13 -> ENSG00000156234 CXCL13 | title: ARID1A and/or KDM6A Mutation and CXCL13 Expression
- NCT05140096 | value: CYP3A4 -> ENSG00000160868 CYP3A4 | title: A Study to Evaluate the Effect of Pharmacokinetics (PK) of Acalabrutinib and Its Active Me
- NCT05174039 | value: CLN3 -> ENSG00000188603 CLN3 | title: An Open-label Safety, Pharmacokinetic, and Efficacy Study of Miglustat for the Treatment o | note: borderline: CLN3 disease, named after the gene
- NCT05233397 | value: IL-6 -> ENSG00000136244 IL6 | title: ACTEMRA® for the Treatment of Pediatric Adamantinomatous Craniopharyngioma
- NCT05251714 | value: CDK4 -> ENSG00000135446 CDK4 | title: CFI-402257, a Potent and Selective TTK Inhibitor, in Solid Tumors and With Fulvestrant in 
- WRONG NCT05317689 | value: PEX10 -> ENSG00000157911 PEX10 | title: Comparing the Effects of Psilocin and Psilocybin in Healthy Adults | note: PEX10 product code (oral psilocybin)
- NCT05650918 | value: CD40 -> ENSG00000101017 CD40 | title: MesoPher/Mitazalimab-combination Therapy in Metastatic Pancreatic Disease (REACtiVe-2 Tria
- NCT05918276 | value: TP53 -> ENSG00000141510 TP53 | title: Clinical Study of Orelabrutinib Combined With BG Regimen First-line Treatment of CLL/SLL
- NCT06220201 | value: CD19 -> ENSG00000177455 CD19 | title: A Study to Evaluate the Safety, Tolerability, Efficacy, and Drug Levels of CC-97540 in Par
- NCT06247995 | value: CDK4 -> ENSG00000135446 CDK4 | title: A Phase I/II, Dose Finding and Optimization Study of [177Lu]Lu-NeoB in Combination With Ca | note: CDK4/6 inhibitor
- NCT06351020 | value: CLDN18 -> ENSG00000066405 CLDN18 | title: LM-302 for the Treatment of Subjects With Claudin18.2-Positive Gastric and Gastroesophagea
- NCT06376162 | value: NPM1 -> ENSG00000181163 NPM1 | title: Ziftomenib in Combination With Chemotherapy for Children With Relapsed/Refractory Acute Le
- NCT06393335 | value: CD19 -> ENSG00000177455 CD19 | title: Safety and Efficacy of Metabolically Armed CD19 CAR-T Cells (Meta10-19) in the Treatment o
- NCT06712173 | value: EZH2 -> ENSG00000106462 EZH2 | title: Linperlisib Combined With EZH2 Inhibitor in Relapsed/Refractory Peripheral T-cell Lymphoma
- NCT06716138 | value: ROS1 -> ENSG00000047936 ROS1 | title: A Study to Investigate ANS03 in Participants With Locally Advanced or Metastatic Solid Tum
- WRONG NCT06718244 | value: CR1 -> ENSG00000203710 CR1 | title: Inaticabtagene Autoleucel (Inati-cel; CNCT19) Treatment for MRD-Positive B-ALL Patients in | note: CR1 = first complete remission
- NCT07092215 | value: TRPV1 -> ENSG00000196689 TRPV1 | title: Mechanisms of Pain Hypersensitivity in a Human Skin Inflammation Model
- NCT07222371 | value: TUBB4A -> ENSG00000104833 TUBB4A | title: An Open-label, Single Center, Single Participant Study of an Experimental Antisense Oligon
- NCT07234019 | value: CD38 -> ENSG00000004468 CD38 | title: Rituximab Combining Anti-CD38 Monoclonal Antibody Versus Rituximab in the Management of Pr
- NCT07242417 | value: GPC3 -> ENSG00000147257 GPC3 | title: TC-G203 for Patients With GPC3-Positive Advanced Solid Tumors
- NCT07326839 | value: NLRP3 -> ENSG00000162711 NLRP3 | title: Orlistat and Weight Management for Uric Acid Control in Obese Gout: A RCT
- NCT07396441 | value: IL-6 -> ENSG00000136244 IL6 | title: Supplementary Kelulut Honey Therapy in Juvenile Open-Angle Glaucoma: Effects on IL-6, RNFL
- NCT07476326 | value: CTLA-4 -> ENSG00000163599 CTLA4 | title: Pharmacokinetics, Safety, and Immunogenicity Comparison of Bmab1700 and Opdivo® as Adjuvan
- NCT07509034 | value: CD276 -> ENSG00000103855 CD276 | title: Autologous B7-H3 Chimeric Antigen Receptor T Cells in Previously Treated Extensive-Stage S
- NCT07540572 | value: KAT6A -> ENSG00000083168 KAT6A | title: A Study to Investigate the Safety, Pharmacokinetics, and Preliminary Efficacy of IDE574 Th

### run-13 symbol_synonym links no longer linked in run 14 (dropped): 37/50 correct

- WRONG NCT00680784 | value: US10 -> ENSG00000008988 RPS20 | title: HKT-500 in Adult Patients With Ankle Sprain | note: HKT-500-US10 protocol code
- NCT00681421 | value: VEGFR1 -> ENSG00000102755 FLT1 | title: Histocompatibility Leukocyte Antigen (HLA)-A*0201 Restricted Peptide Vaccine Therapy in Pa
- NCT00683943 | value: SCA1 -> ENSG00000124788 ATXN1 | title: Lithium Treatment for Patients With Spinocerebellar Ataxia Type I | note: borderline: SCA1 disease, caused by ATXN1
- NCT00772486 | value: CD154 -> ENSG00000102245 CD40LG | title: A Phase Ib Study of ISF35 in Combination With Chemotherapy (FCR) in Subjects With Relapsed
- NCT00893425 | value: CD95 -> ENSG00000026103 FAS | title: Effect of Renin Angiotensin System Blockade on the Fas Antigen (CD95) and Asymmetric Dimet
- NCT01100736 | value: ET-1 -> ENSG00000078401 EDN1 | title: Role of Endothelin-A (ETA) and Endothelin-B (ETB) Receptors in the Vasodilatory Response t
- NCT01334697 | value: CT-1 -> ENSG00000150281 CTF1 | title: Clinical Trial to Assess the Safety, Tolerability and Pharmacokinetics of Cardiotrophin-1  | note: cardiotrophin-1
- WRONG NCT01365104 | value: HIF-1 -> ENSG00000181555 SETD2 | title: Modulation of Cerebral Blood Flow Using Iron Chelators | note: HIF-1 = hypoxia-inducible factor 1, linked to SETD2 (alias HIF-1)
- NCT01573286 | value: GLP-2 -> ENSG00000115263 GCG | title: Safety and Dosing Study of Glucagon-like Peptide 2 (GLP-2) in Infants and Children With In | note: GLP-2 is a GCG gene product
- NCT01907087 | value: CLN2 -> ENSG00000166340 TPP1 | title: A Phase 1/2 Open-Label Dose-Escalation Study to Evaluate Safety, Tolerability, Pharmacokin | note: borderline: CLN2 disease
- WRONG NCT02332707 | value: GT2 -> ENSG00000259207 ITGB3 | title: Efficacy and Safety of Grazoprevir (MK-5172) and Uprifosbuvir (MK-3682) With Elbasvir (MK- | note: GT2 = HCV genotype 2
- NCT02376036 | value: CD32B -> ENSG00000072694 FCGR2B | title: Phase 1 Study of MGD010 in Healthy Subjects
- NCT02485899 | value: CLN2 -> ENSG00000166340 TPP1 | title: An Extension Study to Evaluate the Long-Term Efficacy and Safety of BMN 190 in Patients Wi | note: borderline: CLN2 disease (TPP1 deficiency), CLN2 is the gene's former name
- NCT02648698 | value: CD138 -> ENSG00000115884 SDC1 | title: RCT(Randomized Clinical Trial ) of Antibiotic Therapy in Chronic Endometritis
- WRONG NCT02725268 | value: TORC1 -> ENSG00000105662 CRTC1 | title: A Study of Sapanisertib, Combination of Sapanisertib With MLN1117, Paclitaxel and Combinat | note: TORC1 = mTOR complex 1, linked to CRTC1
- NCT02770820 | value: CD8 -> ENSG00000153563 CD8A | title: Laboratory-Treated (Central Memory/Naive) CD8+ T Cells in Treating Patients With Newly Dia
- NCT03338972 | value: CD8 -> ENSG00000153563 CD8A | title: Immunotherapy With BCMA CAR-T Cells in Treating Patients With BCMA Positive Relapsed or Re
- WRONG NCT03459443 | value: C3G -> ENSG00000107263 RAPGEF1 | title: A Proof of Concept Study for a 12 Month Treatment in Patients With C3G or IC-MPGN Treated  | note: C3G = C3 glomerulopathy
- WRONG NCT03567694 | value: CT133 -> ENSG00000155087 ODF1 | title: Single and Multiple Doses of HA115 and Food Effect in Healthy Adult Volunteers | note: CT133 compound code
- NCT03733990 | value: CLEVER-1 -> ENSG00000010327 STAB1 | title: A Study to Evaluate Safety, Tolerability and Preliminary Efficacy of FP-1305 in Cancer Pat
- NCT03796182 | value: MATE1 -> ENSG00000142494 SLC47A1 | title: Study of PF 04965842 Effect on MATE1/2K Activity in Healthy Participants
- NCT04206605 | value: C1-INH -> ENSG00000149131 SERPING1 | title: A Study of Lanadelumab in Teenagers and Adults to Prevent Acute Attacks of Non-histaminerg
- NCT04210115 | value: PD-L2 -> ENSG00000197646 PDCD1LG2 | title: Study of Pembrolizumab (MK-3475) Versus Placebo in Participants With Esophageal Carcinoma 
- NCT04260529 | value: CD8 -> ENSG00000153563 CD8A | title: CyPep-1 Injections in Cancer Inducing Lymphocyte Infiltrate Accumulations | note: CD8 is CD8A's former symbol
- NCT04410445 | value: CD122 -> ENSG00000100385 IL2RB | title: Study to Compare Adjuvant Immunotherapy of Bempegaldesleukin Combined With Nivolumab Versu
- WRONG NCT04572854 | value: C3G -> ENSG00000107263 RAPGEF1 | title: Study Assessing the Safety and Efficacy of Pegcetacoplan in Post-Transplant Recurrence of  | note: C3G = C3 glomerulopathy
- NCT05001529 | value: IL5R -> ENSG00000091181 IL5RA | title: Flow Cytometry Analysis of Eosinophils in Severe Asthma Patients.
- WRONG NCT05017649 | value: A2A -> ENSG00000243264 IGKV2D-29 | title: Role of A2A Receptor in Hypercholesterolemic Patients | note: A2A = adenosine A2A receptor, linked to IGKV2D-29
- NCT05099549 | value: CD16A -> ENSG00000203747 FCGR3A | title: Safety, Tolerability, and Anti-Tumor Activity of AFM24 in Combination With SNK01 in Subjec
- NCT05233436 | value: HPK1 -> ENSG00000104814 MAP4K1 | title: PF-07265028 As Single Agent And In Combination With Sasanlimab in Advanced or Metastatic S
- WRONG NCT05240560 | value: BP1 -> ENSG00000108813 DLX4 | title: Proof of Concept Study Evaluating BP1.3656 in Patients With Fatigue Following Ischemic Str | note: BP1.3656 product code
- NCT05319730 | value: PD-L2 -> ENSG00000197646 PDCD1LG2 | title: A Study to Evaluate Investigational Agents With or Without Pembrolizumab (MK-3475) in Part
- NCT05462873 | value: NKG2D -> ENSG00000213809 KLRK1 | title: A Study to Investigate the Safety and Tolerability of Intravenous QEQ278 in Patients With 
- WRONG NCT05596786 | value: ILD2 -> ENSG00000185303 SFTPA2 | title: Evaluation of Efficacy and Safety of Rituximab in Patients With Progressive Interstitial L | note: ILD2: trial about interstitial lung disease, linked to SFTPA2
- NCT05732402 | value: PLA2R -> ENSG00000153246 PLA2R1 | title: An Open-label Study of Povetacicept in Autoantibody-Associated Glomerular Diseases
- NCT05880849 | value: APOE4 -> ENSG00000130203 APOE | title: Choline Effects - Pre-symptomatic AD
- NCT06056583 | value: CNT3 -> ENSG00000197506 SLC28A3 | title: Drug Excretion in Breast Milk
- NCT06484075 | value: D1R -> ENSG00000184845 DRD1 | title: Suvorexant for Alcohol Use Disorder (AUD): Neural Mechanisms
- NCT06542250 | value: CD8 -> ENSG00000153563 CD8A | title: A Study to Evaluate Safety, PK, PD and Efficacy of AZD5492, a T Cell-engaging Antibody Tar
- NCT06547619 | value: ET-1 -> ENSG00000078401 EDN1 | title: Role of ET-1, Physical Activity, and Sedentary Behavior in Microvascular Dysfunction Follo | note: endothelin-1
- WRONG NCT06836557 | value: NK-1 -> ENSG00000109956 B3GAT1 | title: Open Label Safety Study of Tradipitant in Idiopathic and Diabetic Gastroparesis | note: NK-1 = neurokinin-1 receptor, linked to B3GAT1
- NCT06856278 | value: NKG2D -> ENSG00000213809 KLRK1 | title: Clinical Study of NKG2D CAR-NK Combined with PD-1 Monoclonal Antibody in the Treatment of 
- NCT06909214 | value: PH20 -> ENSG00000106304 SPAM1 | title: A Study to Evaluate the Clinical Outcomes of Efgartigimod PH20 SC in Adults With New-onset | note: PH20 = human hyaluronidase PH20 (SPAM1) co-formulated with efgartigimod
- WRONG NCT07264595 | value: GS3 -> ENSG00000168724 DNAJC21 | title: A Study (Phase 1b/2) of GS3-007a Oral Treatment in Children With Growth Hormone Deficiency | note: GS3-007a product code
- NCT07266805 | value: C1-INH -> ENSG00000149131 SERPING1 | title: Study of Oral Deucrictibant XR Tablet for Prophylaxis and Deucrictibant Soft Capsule for O
- WRONG NCT07361562 | value: ERRB2 -> ENSG00000119715 ESRRB | title: A Study of a Selective ERBB2 Inhibitor (CGT4255), in Patients With Advanced Solid Tumors | note: ERRB2 is a typo for ERBB2, linked to ESRRB
- NCT07511556 | value: IBM2 -> ENSG00000159921 GNE | title: First-in-human Study of UX016 in GNEM | note: borderline: inclusion body myopathy 2 = GNE myopathy
- NCT07638371 | value: CD8 -> ENSG00000153563 CD8A | title: FORTRAS: A Study of MSK-TCR5 in People With Solid Tumor Cancers
- NCT07671495 | value: CD8 -> ENSG00000153563 CD8A | title: Adjuvant Therapy of Skin Melanoma With Alpha Interferon and Naderin
- NCT07836452 | value: STGD1 -> ENSG00000198691 ABCA4 | title: A Phase 1, First-in-Human Study of CITY-RBP4 in Healthy Volunteers and STGD1 Participants | note: borderline: Stargardt disease 1, caused by ABCA4
