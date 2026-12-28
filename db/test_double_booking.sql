BEGIN;
INSERT INTO customers (id,name,phone) VALUES (901,'Test A','000001'),(902,'Test B','000002');
INSERT INTO technicians (id,name) VALUES (901,'Test Tech');
INSERT INTO visits (id,customer_id,visit_date,slot,appliance)
VALUES (901,901,CURRENT_DATE+1,'09-11','AC'),(902,902,CURRENT_DATE+1,'09-11','Fridge');
INSERT INTO schedule (visit_id,technician_id,visit_date,slot,reason)
VALUES (901,901,CURRENT_DATE+1,'09-11','first booking');
INSERT INTO schedule (visit_id,technician_id,visit_date,slot,reason)
VALUES (902,901,CURRENT_DATE+1,'09-11','should fail');
ROLLBACK;