const d = db.getSiblingDB("voice_agent");

print("--- One saved document ---");
printjson(d.extractions.findOne());

print("--- Cases sent to a human ---");
printjson(d.human_cases.find({}, { _id: 0 }).toArray());

print("--- Flagged by decision agent ---");
printjson(d.decisions.find({ needs_human: true }, { _id: 0 }).toArray());