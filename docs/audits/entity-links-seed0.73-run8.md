# Entity link audit sample: seed 0.73, enrichment run 8

Drawn with `benchmarks/audit_links.py --per-method 25 --seed 0.73`. Only the methods changed
after the first audit were reviewed; other sections were not judged and are omitted.


### intervention / name_split_unique
- ok    NCT00136773 | value: amlodipine -> CHEMBL1491 AMLODIPINE | title: Effects of Amlodipine/Benazepril on Albuminuria in Hypertensive Patients With Type 2 Diabe
- WRONG NCT00533923 | value: GM-CSF -> CHEMBL2107881 REGRAMOSTIM | title: Nonmyeloablative Allogeneic Stem Cell Transplantation From HLA-Matched Unrelated Donor for
- ok    NCT02501161 | value: liraglutide -> CHEMBL4084119 LIRAGLUTIDE | title: A 104 Week Clinical Trial Comparing Long Term Glycaemic Control of Insulin Degludec/Liragl
- WRONG NCT03004183 | value: HSV-tk -> CHEMBL3990040 NALOTIMAGENE CARMALEUCEL | title: SBRT and Oncolytic Virus Therapy Before Pembrolizumab for Metastatic TNBC and NSCLC
- ok    NCT03520686 | value: Nogapendekin alfa inbakicept -> CHEMBL6068330 NOGAPENDEKIN ALFA INBAKICEPT | title: Nogapendekin Alfa Inbakicept for Advanced Non-Small Cell Lung Cancer
- ok    NCT03609047 | value: doxorubicin -> CHEMBL53463 DOXORUBICIN | title: Adjuvant Palbociclib in Elderly Patients With Breast Cancer
- ok    NCT03609047 | value: epirubicin -> CHEMBL417 EPIRUBICIN | title: Adjuvant Palbociclib in Elderly Patients With Breast Cancer
- ok    NCT03952403 | value: HLX04 -> CHEMBL1201583 BEVACIZUMAB | title: A Study of HLX10 in Combination With Carboplatin Plus (+) Pemetrexed With or Without HLX04
- ok    NCT04553133 | value: PF-07104091 -> CHEMBL5201870 TEGTOCICLIB | title: PF-07104091 as a Single Agent and in Combination Therapy
- ok    NCT04895722 | value: Quavonlimab -> CHEMBL4650419 QUAVONLIMAB | title: Evaluation of Co-formulated Pembrolizumab/Quavonlimab (MK-1308A) Versus Other Treatments i
- ok    NCT04895722 | value: Vibostolimab -> CHEMBL4297785 VIBOSTOLIMAB | title: Evaluation of Co-formulated Pembrolizumab/Quavonlimab (MK-1308A) Versus Other Treatments i
- ok    NCT05960773 | value: Decitabine -> CHEMBL1201129 DECITABINE | title: Decitabine/Cedazuridine (INQOVI), an Oral DNA Demethylating Agent, in Subjects With BAP1 C
- ok    NCT05978401 | value: GLS-010 -> CHEMBL4297856 ZIMBERELIMAB | title: Safety, Tolerability, and Efficacy of GLS-012 and GLS-010 in Patients With Advanced Non-Sm
- ok    NCT06101134 | value: rHuPH20 -> CHEMBL1201718 HYALURONIDASE (HUMAN RECOMBINANT) | title: A Study to Evaluate Whether Participants With Melanoma Prefer Subcutaneous vs Intravenous 
- ok    NCT06335355 | value: Adebrelimab -> CHEMBL4297828 ADEBRELIMAB | title: A Phase II/III Study of Adebrelimab in Combination With SHR-8068 and Chemotherapy in Advan
- ok    NCT06449703 | value: liraglutide -> CHEMBL4084119 LIRAGLUTIDE | title: A Trial to Investigate the Single Dose Pharmacokinetics of Insulin Degludec/Liraglutide in
- ok    NCT06559722 | value: Insulin Degludec -> CHEMBL2107869 INSULIN DEGLUDEC | title: A Trial Investigating the Efficacy and Safety of Insulin Degludec/Liraglutide Injection in
- ok    NCT06682572 | value: Avutometinib -> CHEMBL3264002 AVUTOMETINIB | title: A Study of Avutometinib + Defactinib in Recurrent Low-Grade Serous Ovarian Cancer in Japan
- WRONG NCT06739395 | value: PD-L1 -> CHEMBL4298070 PROGRAMMED CELL DEATH 1 LIGAND 1 | title: Precision Medicine Trial Based on Molecular Matching Therapy for Patients With Standard Tr
- ok    NCT06922591 | value: gemcitabine -> CHEMBL888 GEMCITABINE | title: Study to Evaluate the Safety, Tolerability & Efficacy of TNG462 in Combination in PDAC & N
- ok    NCT07059949 | value: Camrelizumab -> CHEMBL4297715 CAMRELIZUMAB | title: Short Course Radiotherapy Followed by CAPOX and Carrilizumab and Bevacizumab or Cetuximab 
- ok    NCT07093762 | value: Atezolizumab -> CHEMBL3707227 ATEZOLIZUMAB | title: Efficacy and Safety Analysis of First-Line ABCP Therapy in Advanced SMARCA4-Mutated NSCLC
- ok    NCT07513376 | value: berahyaluronidase alfa -> CHEMBL5314725 BERAHYALURONIDASE ALFA | title: A Clinical Trial of Adjuvant Intismeran (V940) With or Without Pembrolizumab Coformulated 
- ok    NCT07647016 | value: ivonescimab -> CHEMBL6068451 IVONESCIMAB | title: Trastuzumab Deruxtecan Plus ivonescImab for Hormone Receptor-positive HER2 Negative Advanc
- ok    NCT07824960 | value: Avutometinib -> CHEMBL3264002 AVUTOMETINIB | title: Neoadjuvant Avutometinib/Defactinib and mFOLFIRINOX Combination Therapy in Pancreatic Aden

### mentioned_target / symbol_corroborated
- ok    NCT00162240 | value: PPAR -> ENSG00000186951 PPARA | title: PPAR - Combination With Metformin
- ok    NCT00253539 | value: BRCA1 -> ENSG00000012048 BRCA1 | title: Arzoxifene or Tamoxifen in Preventing Breast Cancer in Premenopausal Women at High Risk fo
- ok    NCT00590109 | value: BRCA2 -> ENSG00000139618 BRCA2 | title: Germline BRCA1 and BRCA2 Mutations in Jewish Women Affected by Breast Cancer
- ok    NCT00817362 | value: HER2 -> ENSG00000141736 ERBB2 | title: Efficacy and Safety of IPI-504 With Trastuzumab Pretreated, Locally Advanced or Metastatic
- ok    NCT01251900 | value: BRCA1 -> ENSG00000012048 BRCA1 | title: BRCA Mutations in Latinas
- ok    NCT01384253 | value: HER-2 -> ENSG00000141736 ERBB2 | title: Safety Study of ²¹²Pb-TCMC-Trastuzumab Radio Immunotherapy
- ok    NCT01992471 | value: BRCA2 -> ENSG00000139618 BRCA2 | title: Multiplex Testing for Breast Cancer Susceptibility: A Pilot Study of Subject Preferences f
- ok    NCT02132403 | value: MUC1 -> ENSG00000185499 MUC1 | title: (PM-01) IMPRIME PGG® With BTH1704 and Gemcitabine for Advanced Pancreatic Cancer
- ok    NCT02225015 | value: BRCA2 -> ENSG00000139618 BRCA2 | title: Cancer Prevention in Women With a BRCA Mutation
- ok    NCT02643303 | value: CTLA-4 -> ENSG00000163599 CTLA4 | title: A Study of Tremelimumab and IV Durvalumab Plus Poly-ICLC in Subjects With Biopsy-accessibl
- ok    NCT02775461 | value: ATM -> ENSG00000149311 ATM | title: Pancreas Registry and High Risk Registry
- ok    NCT02834936 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Clinica Study of Pyrotinib in Patients of Advanced Non-Small Cell Lung Cancer With HER2 
- ok    NCT02873975 | value: CHK1 -> ENSG00000149554 CHEK1 | title: A Study of LY2606368 (Prexasertib) in Patients With Solid Tumors With Replicative Stress o
- ok    NCT03371992 | value: PDL1 -> ENSG00000120217 CD274 | title: Pilot Study of Nilogen 3D-EX and Its Ability to Predict Therapeutic Response to Anti-PD1 o
- ok    NCT03374488 | value: IDO -> ENSG00000131203 IDO1 | title: Pembrolizumab + Epacadostat vs Pembrolizumab + Placebo in Recurrent or Progressive Metasta
- ok    NCT04268550 | value: RET -> ENSG00000165731 RET | title: Targeted Treatment for RET Fusion-Positive Advanced Non-Small Cell Lung Cancer (A LUNG-MAP
- ok    NCT04849273 | value: ALK -> ENSG00000171094 ALK | title: A Study of TPX-0131, a Novel Oral ALK Tyrosine Kinase Inhibitor, in Patients With ALK+ Adv
- ok    NCT04928846 | value: EGFR -> ENSG00000146648 EGFR | title: A Study to Assess Disease Activity and Adverse Events of Intravenous (IV) Telisotuzumab Ve
- ok    NCT05466149 | value: EGFR -> ENSG00000146648 EGFR | title: Efficacy and Safety of Furmonertinib in Patients With Locally Advanced or Metastatic NSCLC
- ok    NCT05625087 | value: PIK3CA -> ENSG00000121879 PIK3CA | title: Detection of Tumor DNA in the Blood of Patients Receiving Standard Therapy for Hormone Rec
- ok    NCT05672095 | value: BRCA1 -> ENSG00000012048 BRCA1 | title: Niraparib and Selenium for the Treatment of Recurrent BRCA Negative Platinum Resistant Ova
- ok    NCT06333678 | value: KRAS -> ENSG00000133703 KRAS | title: A Study Comparing Sotorasib With Durvalumab in People With Non-Small Cell Lung Cancer (NSC
- ok    NCT06470880 | value: BRAF -> ENSG00000157764 BRAF | title: Circulating Tumour DNA Guided Adaptive BRAF and MEK Inhibitor Therapy
- ok    NCT06604689 | value: EGFR -> ENSG00000146648 EGFR | title: AI-guided Prognostication and Cranial Radiotherapy Optimization in EGFR-TKI-treated Non-sm
- ok    NCT07591532 | value: PALB2 -> ENSG00000083093 PALB2 | title: Pregnancy Outcomes After Breast Cancer in Young Women With Germline Pathogenic Variants in

### mentioned_target / symbol_exact
- ok    NCT00597987 | value: BRCA1 -> ENSG00000012048 BRCA1 | title: BRCA1 Haploinsufficiency and Gene Expression
- ok    NCT00705549 | value: ERCC1 -> ENSG00000012061 ERCC1 | title: Individualized Therapy Based of Tumoral mRNA Levels of ERCC1, RRM1 and BRCA1 in Advanced N
- ok    NCT01585805 | value: PALB2 -> ENSG00000083093 PALB2 | title: Gemcitabine Hydrochloride and Cisplatin With or Without Veliparib or Veliparib Alone in Tr
- ok    NCT01596647 | value: CYP1A2 -> ENSG00000140505 CYP1A2 | title: Pharmacokinetic Drug-drug Interaction Study of Dovitinib (TKI258) in Patients With Advance
- ok    NCT02154672 | value: BRCA2 -> ENSG00000139618 BRCA2 | title: Prostate Cancer Screening in Men With Germline BRCA2 Mutations
- ok    NCT02417701 | value: NFE2L2 -> ENSG00000116044 NFE2L2 | title: Sapanisertib in Treating Patients With Stage IV or Recurrent Lung Cancer
- ok    NCT02873975 | value: FBXW7 -> ENSG00000109670 FBXW7 | title: A Study of LY2606368 (Prexasertib) in Patients With Solid Tumors With Replicative Stress o
- ok    NCT03291288 | value: CYP2C9 -> ENSG00000138109 CYP2C9 | title: Effect of Pexidartinib on the Way the Body Processes CYP3A4 and CYP2C9 Substrates (Pharmac
- ok    NCT04182516 | value: BRCA1 -> ENSG00000012048 BRCA1 | title: Study of NMS-03305293 in Pts with Selected Advanced/Metastatic Solid Tumors
- ok    NCT04570332 | value: TLR3 -> ENSG00000164342 TLR3 | title: BO-112 With Pembrolizumab in Unresectable Malignant Melanoma
- ok    NCT04718675 | value: BRCA2 -> ENSG00000139618 BRCA2 | title: A Study of KB-0742 in Participants With Relapsed or Refractory Solid Tumors Including Plat
- ok    NCT04718675 | value: CDK9 -> ENSG00000136807 CDK9 | title: A Study of KB-0742 in Participants With Relapsed or Refractory Solid Tumors Including Plat
- ok    NCT04990037 | value: IL1RAP -> ENSG00000196083 IL1RAP | title: A Study of the Safety and Tolerance of CAN04 in Combination With FOLFIRINOX in Subjects Wi
- ok    NCT05271318 | value: IL2 -> ENSG00000109471 IL2 | title: Oncolytic Adenovirus Coding for TNFa and IL2 (TILT-123) With Pembrolizumab or Pembrolizuma
- ok    NCT05303129 | value: CDK4 -> ENSG00000135446 CDK4 | title: Prognostic Impact of the Neutrophil/Lymphocyte Ratio (NLR) in the Treatment of First-line 
- ok    NCT05787587 | value: PPP2R2A -> ENSG00000221914 PPP2R2A | title: A Study of PARG Inhibitor IDE161 in Participants With Advanced Solid Tumors
- ok    NCT06065059 | value: USP1 -> ENSG00000162607 USP1 | title: Study to Evaluate TNG348 Alone and With a PARP Inhibitor in Patients With BRCA 1/2 Mutant 
- ok    NCT06335355 | value: KEAP1 -> ENSG00000079999 KEAP1 | title: A Phase II/III Study of Adebrelimab in Combination With SHR-8068 and Chemotherapy in Advan
- ok    NCT06417801 | value: CDK4 -> ENSG00000135446 CDK4 | title: Minimally Interventional Study on Prevalence of Emerging ESR1 Mutations in Liquid Biopsy i
- ok    NCT06458712 | value: RAD51D -> ENSG00000185379 RAD51D | title: Study to Assess Safety, Tolerability and Activity of DSB2455 in Participants With Advanced
- ok    NCT06654050 | value: DNMT1 -> ENSG00000130816 DNMT1 | title: Alrizomadlin (APG-115) in Subjects With BAP1 Cancer Syndrome and Early-Stage Mesothelioma
- ok    NCT06975371 | value: CDK4 -> ENSG00000135446 CDK4 | title: Real-World Outcomes of Patients With Metastatic Breast Cancer After Treatment With First-L
- ok    NCT07220629 | value: NLRP3 -> ENSG00000162711 NLRP3 | title: Study to Explore the Safety and Efficacy of NT-0796 as an Adjunct to Semaglutide in Partic
- ok    NCT07795424 | value: CDK4 -> ENSG00000135446 CDK4 | title: Culmerciclib Combined With Letrozole and Dual HER2 Blockade as Neoadjuvant Therapy for HR+
- ok    NCT07900516 | value: CDK4 -> ENSG00000135446 CDK4 | title: A Prospective, Phase II, Exploratory Study Protocol of a Chemotherapy Sensitivity-based Cu

### mentioned_target / symbol_synonym
- ok    NCT00616564 | value: IL-2 -> ENSG00000109471 IL2 | title: Phase II Trial of (IL-2) With Priming and (GM-CSF) in Patients With Advanced Melanoma
- ok    NCT00639925 | value: VEGFR1 -> ENSG00000102755 FLT1 | title: Antiangiogenic Peptide Vaccine Therapy With Gemcitabine in Treating Patient With Pancreati
- ok    NCT00777673 | value: HER2 -> ENSG00000141736 ERBB2 | title: Preoperative Chemotherapy in Triple Negative Invasive Breast Cancer That Can be Removed by
- WRONG NCT01318005 | value: OCP2 -> ENSG00000113558 SKP1 | title: Oral Contraceptive (OC) Estrogen Dose and Breast Proliferation
- ok    NCT01662869 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study of Onartuzumab in Combination With mFOLFOX6 in Participants With Metastatic HER2-N
- ok    NCT02366195 | value: CD8 -> ENSG00000153563 CD8A | title: Single-arm Trial to Evaluate the Role of the Immune Response to Talimogene Laherparepvec i
- ok    NCT03474497 | value: IL-2 -> ENSG00000109471 IL2 | title: UCDCC#272: IL-2, Radiotherapy, and Pembrolizumab in Patients Refractory to Checkpoint Bloc
- ok    NCT03776136 | value: PD-L1 -> ENSG00000120217 CD274 | title: Efficacy and Safety of Lenvatinib (E7080/MK-7902) Plus Pembrolizumab (MK-3475) for Advance
- ok    NCT03850522 | value: PD-L1 -> ENSG00000120217 CD274 | title: PD-L1 Peptide Vaccination in High Risk Smoldering Multiple Myeloma
- ok    NCT03947736 | value: HER2 -> ENSG00000141736 ERBB2 | title: Dynamic Monitoring of HER2 and ctDNA Specific Mutations in Patients With Recurrent or Meta
- ok    NCT04185311 | value: HER2 -> ENSG00000141736 ERBB2 | title: Ipilimumab, Nivolumab, and Talimogene Laherparepvec Before Surgery in Treating Participant
- ok    NCT04732598 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Phase III Study of Bevacizumab and Paclitaxel in Combination With Atezolizumab as a Trea
- ok    NCT04895358 | value: HER2 -> ENSG00000141736 ERBB2 | title: Study of Pembrolizumab (MK-3475) Plus Chemotherapy Versus Placebo Plus Chemotherapy for HR
- ok    NCT05296577 | value: HER2 -> ENSG00000141736 ERBB2 | title: Anlotinib Combination With Vinorelbine in the HER2- Advanced Breast Cancer
- ok    NCT05546476 | value: GDF-15 -> ENSG00000130513 GDF15 | title: Study of the Efficacy and Safety of Ponsegromab in Patients With Cancer, Cachexia and Elev
- ok    NCT05879926 | value: HER2 -> ENSG00000141736 ERBB2 | title: Evaluating the Addition of Adjuvant Chemotherapy to Ovarian Function Suppression Plus Endo
- ok    NCT05963997 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study of Samuraciclib and Elacestrant in Participants With Metastatic or Locally Advance
- ok    NCT06357533 | value: PD-L1 -> ENSG00000120217 CD274 | title: Phase III, Open-label, Study of First-line Dato-DXd in Combination With Rilvegostomig for 
- ok    NCT06431490 | value: HER2 -> ENSG00000141736 ERBB2 | title: A Study of TQB2102 for Injection in the Treatment of HER2-positive Biliary Tract Cancer
- ok    NCT06445972 | value: PD-L1 -> ENSG00000120217 CD274 | title: Substudy 06D: Combination Therapies in Second Line (2L) Gastroesophageal Adenocarcinoma (M
- ok    NCT06472076 | value: PD-L1 -> ENSG00000120217 CD274 | title: A Study of Belrestotug Plus Dostarlimab Compared With Placebo Plus Pembrolizumab in Previo
- ok    NCT07237256 | value: HER2 -> ENSG00000141736 ERBB2 | title: Chemotherapy De-escalation in HR +, HER2-, Intermediate-risk Early Breast Cancer Treated W
- ok    NCT07578415 | value: HER2 -> ENSG00000141736 ERBB2 | title: Shared Decision Making for Patients With HER2-negative Metastatic Breast Cancer (SDM-01)
- ok    NCT07618793 | value: CD8 -> ENSG00000153563 CD8A | title: Intermittent Hypoxic Training as Neoadjuvant Therapy for Lung Squamous Cell Carcinoma
- ok    NCT07939230 | value: FLT3L -> ENSG00000090554 FLT3LG | title: Evaluation of FLT3L Armoured CAR T-cells in HER2 Expressing Malignant Diseases in Adults
