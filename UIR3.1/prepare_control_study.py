"""Подготовить копию модели для серии ControlStudy в AnyLogic.

python3 UIR3.1/prepare_control_study.py /путь/к/новой/папке
Откройте ControlStudy.alp и запустите StudySeries.
Для сохранения завершённых прогонов укажите ту же папку и --collect.
"""
import argparse
import csv
from copy import deepcopy
import gzip
import io
from itertools import product
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
LOADS = (0.50, 0.75, 0.95, 0.99)
SAMPLE_N = 19_200
CONTROL_N = 50_000
SEED = 1
SAMPLE_PLAN = [(flow, rho, SAMPLE_N) for flow, rho in product((1, 2, 3), LOADS)]
CONTROL_PLAN = [(flow, 0.50, CONTROL_N) for flow in (4, 5)]
PLAN = CONTROL_PLAN + SAMPLE_PLAN


def action(agent, block, code):
    embedded = agent.find(f"./EmbeddedObjects/EmbeddedObject[Name='{block}']")
    parameter = embedded.find("./Parameters/Parameter[Name='onEnter']")
    value = parameter.find("Value")
    if value is None:
        value = ET.SubElement(parameter, "Value", Class="CodeValue")
        ET.SubElement(value, "Code")
    element = value.find("Code")
    element.text = code + "\n" + (element.text or "")


def add_parameter(variables, name, java_type, default, offset):
    parameter = deepcopy(variables.find("Variable"))
    parameter.find("Id").text = str(1797847209200 + offset)
    parameter.find("Name").text = name
    parameter.find("Y").text = str(-110 - 35 * offset)
    parameter.find("PresentationFlag").text = "false"
    props = parameter.find("Properties")
    props.find("ParameterEditor/Id").text = str(1797847209210 + offset)
    props.find("Type").text = java_type
    props.find("DefaultValue/Code").text = default
    variables.append(parameter)


def prepare(folder):
    tree = ET.parse(ROOT / "UIR3.1.alp")
    model = tree.getroot().find("Model")
    model.find("Name").text = "ControlStudy"
    database = model.find("Database")
    database.find("Logging").text = "false"
    database.find("AutoExport").text = "false"
    database.find("ExportSettings").clear()
    resources = model.find("ModelResources")
    resources.remove(resources.find("./Resource[Path='latest.xlsx']"))

    agent = model.find("ActiveObjectClasses/ActiveObjectClass")
    variables = agent.find("Variables")
    add_parameter(variables, "pendingTimes", "java.util.IdentityHashMap<Agent, double[]>",
                  "new java.util.IdentityHashMap<>()", 0)
    add_parameter(variables, "sampleWriter", "java.io.PrintWriter", "null", 1)
    action(agent, "s1", f"""if (nArrivals == {SAMPLE_N}) {{
    pendingTimes.put(agent, new double[] {{ time(), 0.0 }});
}}""")
    action(agent, "e2", f"""if (nArrivals == {SAMPLE_N}) {{
    double[] times = pendingTimes.get(agent);
    times[1] = time() - times[0];
}}""")
    action(agent, "e1", f"""if (nArrivals == {SAMPLE_N}) {{
    if (sampleWriter == null) {{
        try {{
            sampleWriter = new java.io.PrintWriter("times_" + flowType + "_" +
                Math.round(100 * rhoNom) + ".csv", "UTF-8");
        }} catch (java.io.IOException error) {{
            throw new java.io.UncheckedIOException(error);
        }}
        sampleWriter.println("wait_s;stay_s");
    }}
    double[] times = pendingTimes.remove(agent);
    sampleWriter.println(times[1] + ";" + (time() - times[0]));
}}""")
    # Потерянные заявки уходят до s1 и не попадают в выборку.
    finish = agent.find("./Functions/Function[Name='saveIfFinished']/Body")
    finish.text = finish.text.replace("resultsFile.close();", """if (sampleWriter != null) {
    sampleWriter.close();
    if (sampleWriter.checkError()) throw new IllegalStateException("Ошибка записи времён");
}
resultsFile.close();""")

    settings = {
        "flowType": "new int[]{" + ",".join(str(f) for f, _, _ in PLAN) + "}[index]",
        "rhoNom": "new double[]{" + ",".join(str(r) for _, r, _ in PLAN) + "}[index]",
        "nArrivals": "new int[]{" + ",".join(str(n) for _, _, n in PLAN) + "}[index]",
        "queueCapacity": "2",
        "lostCount": "0",
        "servedCount": "0",
        "pendingTimes": "new java.util.IdentityHashMap<Agent, double[]>()",
        "sampleWriter": "null",
    }
    study = ET.fromstring(f"""
        <ParamVariationExperiment ActiveObjectClassId="{agent.findtext('Id')}">
          <Id>1797847209101</Id><Name>StudySeries</Name>
          <MaximumMemory>512</MaximumMemory>
          <RandomNumberGenerationType>fixedSeed</RandomNumberGenerationType>
          <CustomGeneratorCode>new Random()</CustomGeneratorCode>
          <SeedValue>{SEED}</SeedValue>
          <SelectionModeForSimultaneousEvents>LIFO</SelectionModeForSimultaneousEvents>
          <LoadRootFromSnapshot>false</LoadRootFromSnapshot>
          <InitialSetupCode>run();</InitialSetupCode>
          <Presentation/>
          <AllowParallelEvaluations>false</AllowParallelEvaluations>
          <UseFreeformParameters>true</UseFreeformParameters>
          <NumberOfRuns>{len(PLAN)}</NumberOfRuns>
          <ModelTimeProperties>
            <StopOption>Stop at specified time</StopOption>
            <InitialDate>1797724800000</InitialDate><InitialTime>0.0</InitialTime>
            <FinalTime>10000000.0</FinalTime>
          </ModelTimeProperties>
          <ReplicationsProperties><UseReplication>false</UseReplication></ReplicationsProperties>
        </ParamVariationExperiment>
    """)
    cursor = list(study).index(study.find("ModelTimeProperties"))
    for variable in variables.findall("Variable"):
        name = variable.findtext("Name")
        if name in settings:
            setting = ET.Element("FreeformParamValue")
            ET.SubElement(setting, "Id").text = variable.findtext("Id")
            expression = ET.SubElement(setting, "Expression", Class="CodeValue")
            ET.SubElement(expression, "Code").text = settings.pop(name)
            study.insert(cursor, setting)
            cursor += 1
    if settings:
        raise ValueError(f"В модели отсутствуют параметры {', '.join(settings)}")
    model.find("Experiments").append(study)

    folder.mkdir()
    tree.write(folder / "ControlStudy.alp", encoding="utf-8", xml_declaration=True)
    (folder / "variant_176.csv").write_bytes((ROOT / "variant_176.csv").read_bytes())
    header = (ROOT / "results.csv").read_text(encoding="utf-8-sig").splitlines()[0]
    (folder / "results.csv").write_text(header + "\n", encoding="utf-8")


def collect(folder):
    with (folder / "results.csv").open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source, delimiter=";")
        columns = reader.fieldnames
        runs = {}
        for row in reader:
            key = int(row["flowType"]), round(float(row["rhoNom"]), 2), int(row["arrived"])
            if key in runs and runs[key] != row:
                raise ValueError(f"Разные результаты для {key}")
            runs[key] = row
    if set(runs) != set(PLAN):
        raise ValueError(f"Состав серии отличается от плана, получено {len(runs)} прогонов")

    samples = io.StringIO(newline="")
    writer = csv.writer(samples, delimiter=";", lineterminator="\n")
    writer.writerow(("flowType", "rhoNom", "wait_s", "stay_s"))
    for flow, rho, n in SAMPLE_PLAN:
        name = f"times_{flow}_{round(100 * rho)}.csv"
        with (folder / name).open(newline="", encoding="utf-8") as source:
            rows = list(csv.DictReader(source, delimiter=";"))
        if len(rows) != int(runs[flow, rho, n]["served"]):
            raise ValueError(f"{name}: число наблюдений отличается от числа обслуженных")
        writer.writerows((flow, rho, row["wait_s"], row["stay_s"]) for row in rows)

    with (ROOT / "control_study_results.csv").open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, [*columns, "seed"], delimiter=";", lineterminator="\n")
        writer.writeheader()
        writer.writerows(dict(runs[key], seed=SEED) for key in PLAN)
    (ROOT / "individual_times.csv.gz").write_bytes(
        gzip.compress(samples.getvalue().encode("utf-8"), mtime=0)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--collect", action="store_true")
    args = parser.parse_args()
    (collect if args.collect else prepare)(args.folder)
