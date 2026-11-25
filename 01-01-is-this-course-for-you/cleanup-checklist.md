# Clean-Up & Cost Protection Checklist

Lesson 1.1 is an orientation lesson and creates **zero** Google Cloud resources. Use this checklist to adopt the cost-protection habits you will apply across every hands-on Build lesson in the course.

---

## Before Your First Lab (Module 1 Setup)

- [ ] Confirm whether your account qualifies for Google's **$300 new-customer free credit** (https://cloud.google.com/free)
- [ ] Keep all course labs inside a dedicated course project so every resource is easy to audit and delete
- [ ] Set a monthly **Cloud Billing budget alert** (covered in Module 1) before deploying any billable service
- [ ] Keep track of optional paid features (**Google Cloud Organization** and **Gemini Enterprise seat**) and enable them only if you intentionally choose to try them

---

## End-of-Session Habit (For Every Build Lesson)

A forgotten idle resource is what turns a free lab into an unexpected bill. After every hands-on session:

- [ ] Run the exact teardown commands listed in that lesson's clean-up checklist
- [ ] Check for running compute and managed services that bill continuously while idle:
  - Agent Runtime / Agent Engine deployments
  - Cloud Run services or jobs with minimum instances > 0
  - GKE clusters and node pools
  - Cloud SQL instances and Memorystore for Redis clusters
  - Vector Search endpoints / indexes
- [ ] Verify in the Google Cloud Console billing report that daily spend matches your expectation
- [ ] Delete unused Cloud Storage buckets, container images, or secrets when a module finishes

---

## Lesson 1.1 Teardown Verification

- [ ] No cloud resources were created in this lesson
- [ ] Optional: remove `check_agent.py` from your scratch folder after confirming `python3 check_agent.py` runs locally
