document.addEventListener("DOMContentLoaded", () => {

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== "") {
            const cookies = document.cookie.split(";");
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + "=")) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    const toggleHoursBtn = document.getElementById("toggle-hours-btn");
    const maintenanceHours = document.getElementById("maintenance-hours");

    if (toggleHoursBtn && maintenanceHours) {
        toggleHoursBtn.addEventListener("click", () => {
            if (maintenanceHours.style.display === "block") {
                maintenanceHours.style.display = "none";
                toggleHoursBtn.textContent = "Show Maintenance Hours";
            } else {
                maintenanceHours.style.display = "block";
                toggleHoursBtn.textContent = "Hide Maintenance Hours";
            }
        });
    }

    const searchInput = document.getElementById("search-input");
    const issuesTbody = document.getElementById("issues-tbody");

    if (searchInput && issuesTbody) {
        searchInput.addEventListener("keyup", () => {
            const filterText = searchInput.value.toLowerCase();
            const rows = issuesTbody.getElementsByTagName("tr");

            for (let row of rows) {
                const rowText = row.textContent.toLowerCase();
                row.style.display = rowText.includes(filterText) ? "" : "none";
            }
        });
    }

    const ajaxAlertContainer = document.getElementById("ajax-alert-container");
    const openCountSpan = document.getElementById("open-count");

    if (issuesTbody) {
        issuesTbody.addEventListener("click", async (event) => {
            if (event.target.classList.contains("ajax-resolve-btn")) {
                const btn = event.target;
                const url = btn.getAttribute("data-url");
                const row = btn.closest("tr");
                const statusCell = row.querySelector(".status-cell");

                btn.disabled = true;
                btn.textContent = "Updating...";

                try {
                    const response = await fetch(url, {
                        method: "POST",
                        headers: {
                            "X-CSRFToken": getCookie("csrftoken"),
                            "Content-Type": "application/json",
                        },
                    });

                    const data = await response.json();

                    if (response.ok && data.success) {
                        statusCell.innerHTML = `<span class="status resolved">Resolved</span>`;
                        btn.textContent = "Completed";
                        btn.classList.remove("ajax-resolve-btn");
                        btn.classList.add("btn-disabled");

                        if (openCountSpan) {
                            openCountSpan.textContent = data.open_count;
                        }

                        if (ajaxAlertContainer) {
                            ajaxAlertContainer.innerHTML = `<div class="alert-banner">${data.message}</div>`;
                        }
                    } else {
                        btn.disabled = false;
                        btn.textContent = "Resolve";
                        alert(data.error || "Failed to update ticket.");
                    }
                } catch (err) {
                    btn.disabled = false;
                    btn.textContent = "Resolve";
                    console.error("Fetch API Error:", err);
                }
            }
        });
    }

    const issueForm = document.getElementById("issue-form");
    const categorySelect = document.getElementById("category");
    const urgencyInput = document.getElementById("urgency");
    const estSlaSpan = document.getElementById("est-sla");
    const estCostSpan = document.getElementById("est-cost");

    function updateEstimates() {
        if (!categorySelect || !urgencyInput || !estCostSpan || !estSlaSpan) return;

        const selectedOption = categorySelect.options[categorySelect.selectedIndex];
        const baseCost = parseFloat(selectedOption?.getAttribute("data-cost")) || 500;
        const baseSla = parseInt(selectedOption?.getAttribute("data-sla"), 10) || 24;
        const urgency = Math.min(5, Math.max(1, parseInt(urgencyInput.value, 10) || 1));

        const calculatedCost = baseCost * urgency;
        const calculatedHours = Math.max(2, Math.round(baseSla / urgency));

        estCostSpan.textContent = calculatedCost.toLocaleString();
        estSlaSpan.textContent = `${calculatedHours} Hours`;
    }

    if (categorySelect && urgencyInput) {
        categorySelect.addEventListener("change", updateEstimates);
        urgencyInput.addEventListener("input", updateEstimates);
        updateEstimates();
    }

    if (issueForm) {
        issueForm.addEventListener("submit", (event) => {
            const location = document.getElementById("location").value.trim();
            const description = document.getElementById("description").value.trim();
            const feedbackDiv = document.getElementById("form-feedback");

            if (!location || !description) {
                event.preventDefault();
                feedbackDiv.style.color = "#c0392b";
                feedbackDiv.textContent = "Error: Please enter both room number and description.";
            }
        });
    }
});