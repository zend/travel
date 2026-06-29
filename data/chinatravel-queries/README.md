---
license: cc-by-nc-sa-4.0
configs:
- config_name: default
  data_files:
  - split: easy
    path: easy.csv
  - split: medium
    path: medium.csv
  - split: human
    path: human.csv
  - split: preference_base50
    path: preference_base50.csv
- config_name: test
  data_files:
  - split: human1000
    path: human1000.csv
- config_name: preference
  data_files:
  - split: preference0_base50
    path: preference0_base50.csv
  - split: preference1_base50
    path: preference1_base50.csv
  - split: preference2_base50
    path: preference2_base50.csv
  - split: preference3_base50
    path: preference3_base50.csv
  - split: preference4_base50
    path: preference4_base50.csv
  - split: preference5_base50
    path: preference5_base50.csv
task_categories:
  - text-generation
  - text2text-generation
language:
- zh
---

# ChinaTravel Dataset

ChinaTravel is a benchmark meticulously designed to provide a comprehensive and scalable evaluation framework for language agents in multi-day multi-POI travel planning. See our [paper](https://arxiv.org/pdf/2412.13682) for more details.

## Introduction

In ChinaTravel, for a given query, language agents are expected to use the provided tools in sandbox to collect information and generate a travel plan in json format. The plan should include a list of POIs (restaurants, attractions, accommodations and intercity transportation hubs) and inner-city transportation routes for each day.

## Split

- **Default**
  - **Easy**: 300 queries with at most one extra constraint.
  - **Medium**: 150 queries with complex constraints.
  - **Human**: 154 queries produced by humans. Queries in this split are more diverse and may contain unseen constraints in the easy and medium splits.
  - **Preference_base50 Split**: 50 base queries used for preference config.

- **Test**
  - **Human1000**: 1000 test queries.
- **Preference**
  - **Preference0_base50**: More attractions.
  - **Preference1_base50**: Less inner-city transports time.
  - **Preference2_base50**: Less average transport time to restaurants.
  - **Preference3_base50**: More spending on food.
  - **Preference4_base50**: Less spending on accommodation.
  - **Preference5_base50**: Shorter distance to \[poi\].


## Record Layout

- "uid": The unique identifier for each query.
- "tag": The tag of the query.
- "start_city": The departure city.
- "target_city": The destination city.
- "days": The number of days for the travel.
- "people_number": The number of people involved in the travel.
- "limit_rooms": Whether there is a room limitation.
- "limits_room_type": Whether there is a room type limitation.
- "hard_logic_py": The python codes for the constraints.
- "nature_language": The natural language description or request related to the travel plan.
- "nature_language_en": The English translation of the natural language description.

The keys below are only in preference config:

- "preference": The description of the preference.
- "preference_en": The English translation of the description of the preference.
- "preference_py": The python codes for the preference.

## Citation

If our paper or related resources prove valuable to your research, we kindly ask for citation. Please feel free to contact us with any inquiries.

```bib
@article{Shao2024ChinaTravel,
      title={ChinaTravel: A Real-World Benchmark for Language Agents in Chinese Travel Planning}, 
      author={Jie-Jing Shao and Xiao-Wen Yang and Bo-Wen Zhang and Baizhi Chen and Wen-Da Wei and Guohao Cai and Zhenhua Dong and Lan-Zhe Guo and Yu-feng Li},
      year={2024},
      journal={arXiv preprint arXiv: 2412.13682},
      url={https://arxiv.org/abs/2412.13682}, 
}
```